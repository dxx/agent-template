import asyncio
from typing import Any, Literal

from langchain.agents.middleware.human_in_the_loop import (
    DecisionType as HITLDecisionType,
)
from langchain.agents.middleware.types import (
    AgentState,
    ContextT,
)
from langchain.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage, ToolCall
from langgraph.runtime import Runtime

from agent.hitl.actions import render_action_markdown
from agent.llm import create_chat_model

sys_prompt = """
你是一个专业的审核提示词助手，擅长优化提示词的内容。
不要过度思考，只需要优化内容，快速回复
"""

user_prompt = """
现在用户需要进行审批，原始审批内容如下：

{content}

检查和翻译以上审核的内容，把审批信息以用户友好的方式告诉用户
记住：不要给用户出选择，不要询问用户审批
"""


DecisionType = Literal["approve", "reject"]
"""approve=通过 reject=拒绝"""


default_allowed_decisions: list[DecisionType] = ["approve", "reject"]
"""工具内 hitl_interrupt 用：只允许 approve / reject"""


hitl_allowed_decisions: list[HITLDecisionType] = list(default_allowed_decisions)
"""HumanInTheLoopMiddleware 的 interrupt_on 用 SDK 的 DecisionType 列表"""


_decision_llm: BaseChatModel | None = None
_decision_llm_lock = asyncio.Lock()


async def _get_decision_llm() -> BaseChatModel:
    """惰性创建审批描述用的模型。

    不在模块导入时创建，避免仅为了引用类型（如 web.schemas 导入 DecisionType）
    就初始化 LLM 客户端。使用异步锁保证并发首次调用只创建一个实例。
    """
    global _decision_llm
    if _decision_llm is None:
        async with _decision_llm_lock:
            if _decision_llm is None:
                _decision_llm = create_chat_model(enable_thinking=False)
    return _decision_llm


def default_markdown_description_callable(
    tool_call: ToolCall,
    state: AgentState[Any],
    runtime: Runtime[ContextT],
) -> str:
    """默认的审批描述内容处理。

    按动作名取对应的 action_handle，用通用 Markdown 格式渲染审批内容。

    不调用 LLM，因此不会阻塞事件循环。签名遵循 langchain
    HumanInTheLoopMiddleware 的约定：(tool_call, state, runtime)。
    """
    return render_action_markdown(tool_call["name"], tool_call["args"])


async def hitl_llm_description_callable(
    name: str,
    args: dict[str, Any],
    cxt: Any = None,
) -> str:
    """根据指定动作的审批描述内容处理。

    签名遵循 hitl_interrupt 的约定：(name, args, cxt)，与
    default_markdown_description_callable 的 (tool_call, state, runtime) 不是同一套，
    不要混用。

    Args:
        name: 动作名称。
        args: 动作参数。
        cxt: 上下文信息，可选。
    """
    content = f"执行: {name}, 参数内容: {args}\n"
    ai_message = await (await _get_decision_llm()).ainvoke(
        [
            SystemMessage(content=sys_prompt),
            HumanMessage(content=user_prompt.format(content=content))
        ],
        config={"tags": ["nostream"]}
    )

    return ai_message.text
