"""带权限的 Router Agent 体系。

与 `agent.router`（无权限的常规体系）并行存在，互不影响：

- 常规体系：`/chat/stream`、`/router/chat/stream`
- 权限体系：`/permission/chat/stream`、`/router/permission/chat/stream`

权限体系的做法：

- 路由编排方式与常规体系一致，额外做两层权限控制
- **代理权限**：路由提示词里的代理清单按 `AppAgentContext.permission_agents`
  过滤，模型看不到无权调用的代理；调用前再兜底校验一次
- **工具权限**：各任务代理挂载 `ToolPermissionMiddleware`（放在 middleware
  列表最后），按 `AppAgentContext.permission_tools` 过滤工具
"""

import asyncio
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import summarization
from langchain.agents.middleware.types import AgentState
from langgraph.graph.state import CompiledStateGraph

from agent.llm import create_chat_model
from agent.memory import (
    AppAgentContext,
    get_checkpointer,
    get_store,
)
from agent.memory.namespace import ns
from agent.middleware import (
    MessageRecordMiddleware,
    RouteAgentMiddleware,
    SummarizationMiddleware,
    SystemTimeMiddleware,
    ToolCallsPatchMiddleware,
    ToolErrorHandlingMiddleware,
)
from agent.middleware.prebuild.task_agent import AgentPermissionPolicy
from agent.router.permission.file_manager import PermissionFileManagerAgent
from agent.router.permission.greeting import PermissionGreetingAgent
from agent.router.permission.research import PermissionResearchAgent
from agent.router.permission.review import PermissionReviewAgent
from agent.router.permission.user import PermissionUserAgent
from agent.router.permission.writing import PermissionWritingAgent

_permission_router_agent: CompiledStateGraph[
    AgentState, AppAgentContext, Any, Any
] | None = None
_permission_router_agent_lock = asyncio.Lock()

_message_record_middleware: MessageRecordMiddleware | None = None


def get_message_record_middleware():
    global _message_record_middleware
    if _message_record_middleware is None:
        _message_record_middleware = MessageRecordMiddleware(
            store=get_store(),
            namespace=ns("message_history"),
            trigger_size=120,
        )
    return _message_record_middleware


def create_permission_router_agent() -> CompiledStateGraph[
    AgentState, AppAgentContext, Any, Any
]:
    """创建带权限的路由编排 Agent。

    任务代理比常规体系多一个 `user` 代理，权限粒度更细，便于验证
    「模型看不到无权代理」与「调用前兜底」。
    """

    checkpointer = get_checkpointer()
    store = get_store()

    message_record_middleware = get_message_record_middleware()

    agents = [
        PermissionWritingAgent(),
        PermissionResearchAgent(),
        PermissionReviewAgent(),
        PermissionGreetingAgent(),
        PermissionFileManagerAgent(),
        PermissionUserAgent(),
    ]

    route_agent_middleware = RouteAgentMiddleware(
        graph_name="permission_router_graph",
        router_model=create_chat_model(enable_thinking=False),
        agents=agents,
        context_schema=AppAgentContext,
        # 代理权限：可见清单按权限过滤，调用前兜底校验
        agent_permission=AgentPermissionPolicy(),
    )

    return create_agent(
        name="permission_router_agent",
        model=create_chat_model(enable_thinking=False),
        context_schema=AppAgentContext,
        checkpointer=checkpointer,
        store=store,
        middleware=[
            route_agent_middleware,
            # 注入系统当前时间提示词
            SystemTimeMiddleware(),
            # 中间件执行规则
            # before_* hooks: First to last
            # after_* hooks: Last to first (reverse)
            # wrap_* hooks: Nested (first middleware wraps all others)
            SummarizationMiddleware(
                model=create_chat_model(),
                trigger=[
                    ("tokens", 10000),  # 当 Token 数量达到 10000 时触发
                    ("messages", 30),  # 当消息数量达到 30 条消息时触发
                ],
                keep=("messages", 20),  # 保留多少最近 20 条消息
                summary_prompt=summarization.DEFAULT_SUMMARY_PROMPT + "\n<note>请用中文总结</note>",
            ),
            ToolCallsPatchMiddleware(),
            ToolErrorHandlingMiddleware(),
            message_record_middleware,  # type: ignore[arg-type]
        ]
    )


async def get_permission_router_agent() -> CompiledStateGraph[
    AgentState, AppAgentContext, Any, Any
]:
    """获取全局带权限的路由 Agent，避免并发请求重复初始化。"""
    global _permission_router_agent
    if _permission_router_agent is not None:
        return _permission_router_agent

    async with _permission_router_agent_lock:
        if _permission_router_agent is None:
            _permission_router_agent = create_permission_router_agent()
        return _permission_router_agent
