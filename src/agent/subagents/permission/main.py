"""带工具权限的 Agent 体系。

与 `agent.subagents`（无权限的常规体系）并行存在，互不影响：

- 常规体系：`/chat/stream`、`/router/chat/stream`
- 权限体系：`/permission/chat/stream`

权限体系的做法：

- 主 Agent 与子 Agent 的组装方式与常规体系一致，额外挂载
  `ToolPermissionMiddleware`（放在 middleware 列表最后）
- 权限从运行上下文 `AppAgentContext.permission_tools` 读取，
  由接口层根据请求方身份解析后传入
"""

import asyncio
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import summarization
from langgraph.graph.state import CompiledStateGraph

from agent.llm import create_chat_model
from agent.memory import (
    AppAgentContext,
    AppAgentState,
    get_checkpointer,
    get_store,
)
from agent.memory.namespace import ns
from agent.middleware import (
    MessageRecordMiddleware,
    SubAgentMiddleware,
    SummarizationMiddleware,
    SystemTimeMiddleware,
    ToolCallsPatchMiddleware,
    ToolErrorHandlingMiddleware,
)
from agent.middleware.prebuild.task_agent import AgentPermissionPolicy
from agent.prompts import AGENT_PROMPT_MAIN
from agent.subagents.permission.file_manager import PermissionFileManagerAgent
from agent.subagents.permission.greeting import PermissionGreetingAgent
from agent.subagents.permission.research import PermissionResearchAgent
from agent.subagents.permission.user import PermissionUserAgent

_permission_main_agent: CompiledStateGraph[
    AppAgentState, AppAgentContext, Any, Any
] | None = None
_permission_main_agent_lock = asyncio.Lock()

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


def create_permission_main_agent() -> CompiledStateGraph[
    AppAgentState, AppAgentContext, Any, Any
]:
    """创建带工具权限的主 Agent"""

    main_chat_model = create_chat_model(enable_thinking=False)

    summarization_chat_model = create_chat_model()

    checkpointer = get_checkpointer()
    store = get_store()

    message_record_middleware = get_message_record_middleware()

    sub_agents = [
        PermissionFileManagerAgent(),
        PermissionUserAgent(),
        PermissionResearchAgent(),
        PermissionGreetingAgent(),
    ]

    return create_agent(
        name="permission_main_agent",
        system_prompt=AGENT_PROMPT_MAIN,
        model=main_chat_model,
        context_schema=AppAgentContext,
        state_schema=AppAgentState,
        checkpointer=checkpointer,
        store=store,
        middleware=[
            SubAgentMiddleware(
                sub_agents=sub_agents,
                # 代理权限：可见清单按权限过滤，调用前兜底校验
                agent_permission=AgentPermissionPolicy(),
            ),
            # 注入系统当前时间提示词
            SystemTimeMiddleware(),
            # 中间件执行规则
            # before_* hooks: First to last
            # after_* hooks: Last to first (reverse)
            # wrap_* hooks: Nested (first middleware wraps all others)
            SummarizationMiddleware(
                model=summarization_chat_model,
                trigger=[
                    ("tokens", 10000),  # 当 Token 数量达到 10000 时触发
                    ("messages", 30),  # 当消息数量达到 30 时触发
                ],
                keep=("messages", 20),  # 保留多少最近 20 条消息
                summary_prompt=summarization.DEFAULT_SUMMARY_PROMPT + "\n<note>请用中文总结</note>",
            ),
            ToolCallsPatchMiddleware(),
            ToolErrorHandlingMiddleware(),
            message_record_middleware,  # type: ignore[arg-type]
        ],
    )


async def get_permission_main_agent() -> CompiledStateGraph[
    AppAgentState, AppAgentContext, Any, Any
]:
    """获取全局带权限的主 Agent，避免并发请求重复初始化。"""
    global _permission_main_agent
    if _permission_main_agent is not None:
        return _permission_main_agent

    async with _permission_main_agent_lock:
        if _permission_main_agent is None:
            _permission_main_agent = create_permission_main_agent()
        return _permission_main_agent
