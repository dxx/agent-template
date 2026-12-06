from typing import Any

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain.tools.tool_node import ToolCallRequest

from agent.hitl import default_allowed_decisions, default_markdown_description_callable
from agent.hitl.actions import ACTION_WRITE_FILE
from agent.llm import create_chat_model
from agent.memory.context import AppAgentContext
from agent.middleware import RouteTaskAgent, ToolPermissionMiddleware
from agent.prompts import AGENT_DESCRIPTION_FILE_MANAGER, AGENT_PROMPT_FILE_MANAGER
from agent.subagents import SubAgentEnum
from agent.tools import read_file, write_file


class PermissionFileManagerAgent(RouteTaskAgent):
    """带权限的文件管理代理。

    与常规体系的 FileManagerAgent 结构一致，区别是多挂了
    `ToolPermissionMiddleware`：无权使用的文件工具不会出现在模型可见的
    工具列表和提示词里。
    """

    def __init__(self):
        # 工具权限过滤。必须放在最后（最内层）
        permission_mw = ToolPermissionMiddleware[
            AgentState[Any], AppAgentContext, Any
        ]()

        def _when_permitted(request: ToolCallRequest) -> bool:
            """仅当工具在当前上下文中可用时才触发 HITL 审批。

            可见性过滤只约束模型可见的工具列表，无法阻止模型凭历史消息重新
            调用已被收回权限的工具。这里让无权限的调用跳过 HITL，直接落到
            `permission_mw` 的强制点被拒绝，避免弹出无效审批。复用同一个
            中间件实例，保证与强制点使用完全一致的判定（含 allowed_tools）。
            """
            return permission_mw.is_permitted(
                request.tool_call.get("name", ""),
                request.runtime.context,
            )

        agent = create_agent(
            model=create_chat_model(enable_thinking=False),
            name=SubAgentEnum.FILE_MANAGER.value,
            system_prompt=AGENT_PROMPT_FILE_MANAGER,
            context_schema=AppAgentContext,
            tools=[read_file, write_file],
            middleware=[
                HumanInTheLoopMiddleware[AgentState[Any], AppAgentContext, Any](
                    interrupt_on={
                        ACTION_WRITE_FILE: {
                            "allowed_decisions": default_allowed_decisions,
                            "description": default_markdown_description_callable,
                            "when": _when_permitted,
                        },
                        "read_file": {
                            "allowed_decisions": default_allowed_decisions,
                            "description": "读取文件需要审批",
                            "when": _when_permitted,
                        },
                    }
                ),
                permission_mw,
            ],
        )

        super().__init__(
            name=SubAgentEnum.FILE_MANAGER.value,
            description=AGENT_DESCRIPTION_FILE_MANAGER,
            agent=agent,
        )
