"""带权限的路由对话服务。

与 `web.service.router_chat_service`（无权限）并行存在。

流程差异：

- 使用带权限的路由 Agent（`agent.router.permission.get_permission_router_agent`）
- 运行上下文中带上 `permission_tools` 与 `permission_agents`：
  - `permission_tools` 由 `ToolPermissionMiddleware` 过滤工具
  - `permission_agents` 由路由中间件过滤可调用的代理
- 事件渲染复用 `web.service.router_chat_service` 里的渲染函数，保持前端交互一致
"""

import uuid
from collections.abc import AsyncIterator
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from agent.executor import EventType, stream_events
from agent.memory import AppAgentContext
from agent.memory.router_state import AgentTask
from agent.router.permission import get_permission_router_agent
from agent.subagents import SubAgentEnum
from log import get_logger
from session import format_thread_id
from web.schemas import (
    AppState,
    ChatResponse,
    ResponseMsgTypeEnum,
    RouterChatRequest,
)

# 复用常规体系的渲染函数，保证前端事件格式一致
from web.service.router_chat_service import (
    _log_state,
    _render_completed_message,
    _render_interrupt,
    _render_message_chunk,
)

logger = get_logger(__name__)

# 权限版路由可调用的代理
_PERMISSION_ROUTER_AGENT_NAMES = frozenset(
    {
        SubAgentEnum.WRITING.value,
        SubAgentEnum.RESEARCH.value,
        SubAgentEnum.REVIEW.value,
        SubAgentEnum.GREETING.value,
        SubAgentEnum.FILE_MANAGER.value,
        SubAgentEnum.USER.value,
    }
)


async def router_permission_chat_response(
    app_state: AppState,
    request: RouterChatRequest,
) -> AsyncIterator[ChatResponse]:
    """带权限的路由 Agent 流式对话响应。

    Args:
        app_state: 请求状态。`permission_tools` 为当前用户可用的工具名集合，
            `permission_agents` 为当前用户可调用的代理名集合。
        request: 对话请求。
    """

    router_agent = await get_permission_router_agent()

    content = request.content
    decision = request.decision

    inputs = {
        "messages": [{"role": "user", "content": content}],
    }

    # 解析指定的代理。名称未注册时返回错误
    agents, error = _parse_agents(request.agents)

    if error:
        logger.warning("Invalid agents, error=%s", error)
        yield ChatResponse(
            msg_id=str(uuid.uuid4()),
            msg_type=ResponseMsgTypeEnum.ERROR,
            content=error,
        )
        return

    context = AppAgentContext(
        user_id=app_state.user_id,
        chat_id=app_state.chat_id,
        agents=agents,
        permission_tools=(
            frozenset(app_state.permission_tools)
            if app_state.permission_tools is not None
            else None
        ),
        permission_agents=(
            frozenset(app_state.permission_agents)
            if app_state.permission_agents is not None
            else None
        ),
    )

    thread_id = format_thread_id(app_state.user_id, app_state.chat_id)

    config = RunnableConfig(configurable={"thread_id": thread_id})

    resume = _resume(decision)

    logger.info("router permission resume=%s", resume)

    if resume:
        inputs = Command(resume=resume)

    try:
        async for event in stream_events(
            agent=router_agent,
            inputs=inputs,
            config=config,
            context=context,
            # 收集 RouteAgentMiddleware 构建的节点
            extra_nodes=["router", "join"],
            subgraphs=True,
        ):
            # 消息类型
            if event.event_type == EventType.MESSAGE:
                # LLM Token
                chat_response = _render_message_chunk(event)
                if chat_response:
                    yield chat_response
            elif event.event_type in (EventType.MODEL, EventType.TOOLS):
                # create_agent 构建的 subgraph 中的 model 或 tools 节点
                # 最新的一条消息
                chat_response = _render_completed_message(event)
                if chat_response:
                    yield chat_response
            elif event.event_type == EventType.UPDATE:
                # 以下是 RouteAgentMiddleware 构建的节点
                # 当前更新格式：agent.memory.router_state.RouterState
                state = event.state or {}
                if event.node == "router":
                    routers = state.get("routers", [])
                    if routers:
                        yield ChatResponse(
                            msg_id=str(uuid.uuid4()),
                            msg_type=ResponseMsgTypeEnum.PROCESS,
                            content="路由到 " + "、".join(router["name"] for router in routers),
                        )
                        _log_state(state)
                    else:
                        yield ChatResponse(
                            msg_id=str(uuid.uuid4()),
                            msg_type=ResponseMsgTypeEnum.PROCESS,
                            content="没有找到路由",
                        )
                if event.node == "join":
                    final_result = state.get("final_result", "")
                    if final_result:
                        yield ChatResponse(
                            msg_id=str(uuid.uuid4()),
                            msg_type=ResponseMsgTypeEnum.PROCESS,
                            content=f"处理结果: {final_result}",
                        )
                # RouteAgentMiddleware 构建的节点结束
            elif event.event_type == EventType.INTERRUPT:
                # 只返回根 graph 触发的中断，避免重复提示。
                chat_response = _render_interrupt(event)
                if chat_response:
                    yield chat_response
    except Exception as e:
        logger.error("Router permission chat error, e=%s", str(e), exc_info=e)
        yield ChatResponse(
            msg_id=str(uuid.uuid4()),
            msg_type=ResponseMsgTypeEnum.ERROR,
            content=f"{str(e)}",
        )


def _parse_agents(
    agents: list[AgentTask] | None,
) -> tuple[list[AgentTask] | None, str | None]:
    """解析指定的代理。

    返回 (代理列表, 错误信息)。名称或任务内容为空的静默忽略，
    名称未注册的返回错误信息。是否有权调用由路由中间件判定。
    """

    if not agents:
        return None, None

    parsed = []
    for agent in agents:
        name = agent["name"].strip()
        query = agent["query"].strip()

        if not name or not query:
            logger.warning(
                "Ignore invalid agent, name=%s, query=%s",
                agent["name"],
                agent["query"],
            )
            continue

        if name not in _PERMISSION_ROUTER_AGENT_NAMES:
            return None, f"未知的代理: {name}"

        parsed.append({"name": name, "query": query})

    return parsed or None, None


def _resume(decision: Any) -> dict | None:
    """把审批决策转成 graph 的 resume 数据。"""

    if not decision:
        return None

    return {
        # 决策 id。对应中断时的审批 id
        decision.decision_id: {
            "decisions": [
                # 多个审批，按顺序对应。必须和要审批的数量一致
                _build_decision(item)
                for item in decision.items
            ]
        }
    }


def _build_decision(item: Any) -> dict:
    """构造单个决策。"""

    if item.decision_type == "reject":
        # reject 时补充明确说明，避免模型把用户拒绝当作工具执行结果后反复重试
        message = (
            f"用户已拒绝该操作：{item.description}。该工具调用未执行，"
            "请不要重试该工具调用，直接向用户说明操作已取消即可。"
        )
    else:
        message = item.description

    return {"type": item.decision_type, "message": message}
