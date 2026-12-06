"""带工具权限的对话服务。

与 `web.service.chat_service`（无权限）并行存在。

流程差异：

- 使用带权限的主 Agent（`agent.subagents.permission.get_permission_main_agent`）
- 运行上下文中带上 `permission_tools`，由 `ToolPermissionMiddleware` 按权限
  过滤工具与提示词
- 事件渲染复用 `web.service.chat_service` 里的渲染函数，保持前端交互一致
"""

import uuid
from collections.abc import AsyncIterator

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from agent.executor import EventType, stream_events
from agent.memory import AppAgentContext, AppAgentState
from agent.subagents.permission import get_permission_main_agent
from log import get_logger
from session import format_thread_id
from web.schemas import (
    AppState,
    ChatRequest,
    ChatResponse,
    ResponseMsgTypeEnum,
)

# 复用常规体系的渲染函数，保证前端事件格式一致
from web.service.chat_service import (
    _render_completed_message,
    _render_interrupt,
    _render_message_chunk,
)

logger = get_logger(__name__)


async def permission_chat_response(
    app_state: AppState,
    request: ChatRequest,
) -> AsyncIterator[ChatResponse]:
    """带工具权限的流式对话。

    Args:
        app_state: 请求状态。`permission_tools` 为当前用户可用的工具名集合，
            `permission_agents` 为当前用户可调用的代理名集合。
        request: 对话请求。
    """

    main_agent = await get_permission_main_agent()

    content = request.content
    decision = request.decision

    # state 初始值
    state = AppAgentState(sub_agent_calls=[])  # type: ignore[typeddict-item]
    inputs = {
        "messages": [{"role": "user", "content": content}],
        # 将 state 字段拆开传递
        **state,
    }

    context = AppAgentContext(
        user_id=app_state.user_id,
        chat_id=app_state.chat_id,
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

    logger.info("permission chat resume=%s", resume)

    if resume:
        inputs = Command(  # type: ignore[assignment]
            resume=resume
        )

    try:
        async for event in stream_events(
            agent=main_agent,
            inputs=inputs,
            config=config,
            context=context,
            # 开启子 graph 流事件
            subgraphs=True,
        ):
            # 消息类型
            if event.event_type == EventType.MESSAGE:
                # LLM Token
                chat_response = _render_message_chunk(event)
                if chat_response:
                    yield chat_response
            elif event.event_type in (EventType.MODEL, EventType.TOOLS):
                # graph 中节点数据
                # model 或 tools 节点
                # 最新的一条消息
                chat_response = _render_completed_message(event)
                if chat_response:
                    yield chat_response
            elif event.event_type == EventType.INTERRUPT:
                # 只返回主 agent 触发的中断，开启子 graph 流事件
                chat_response = _render_interrupt(event)
                if chat_response:
                    yield chat_response
    except Exception as e:
        logger.error("Permission chat error, e=%s", str(e), exc_info=e)
        yield ChatResponse(
            msg_id=str(uuid.uuid4()),
            msg_type=ResponseMsgTypeEnum.ERROR,
            content=f"{e!s}",
        )


def _resume(decision) -> dict | None:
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


def _build_decision(item) -> dict:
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
