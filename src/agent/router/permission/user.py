from typing import Any

from langchain.agents import create_agent

from agent.llm import create_chat_model
from agent.memory import AppAgentContext, AppAgentState
from agent.middleware import RouteTaskAgent, ToolPermissionMiddleware
from agent.prompts import AGENT_DESCRIPTION_USER, AGENT_PROMPT_USER
from agent.subagents import SubAgentEnum
from agent.tools import user


class PermissionUserAgent(RouteTaskAgent):
    """带权限的用户代理。

    与常规体系的 UserAgent 结构一致，区别是多挂了
    `ToolPermissionMiddleware`：无权使用的用户资料工具不会出现在模型可见的
    工具列表和提示词里。
    """

    def __init__(self):
        agent = create_agent(
            model=create_chat_model(enable_thinking=False),
            name=SubAgentEnum.USER.value,
            system_prompt=AGENT_PROMPT_USER,
            context_schema=AppAgentContext,
            # 子代理需要访问 state 时配置
            state_schema=AppAgentState,
            tools=[user.save_user_info, user.get_user_info],
            middleware=[
                # 工具权限过滤。必须放在最后
                ToolPermissionMiddleware[AppAgentState, AppAgentContext, Any](),
            ],
        )

        super().__init__(
            name=SubAgentEnum.USER.value,
            description=AGENT_DESCRIPTION_USER,
            agent=agent,
        )
