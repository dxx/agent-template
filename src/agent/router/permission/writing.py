from typing import Any

from langchain.agents import create_agent

from agent.llm import create_chat_model
from agent.memory.context import AppAgentContext
from agent.middleware import RouteTaskAgent
from agent.prompts import AGENT_DESCRIPTION_WRITING, AGENT_PROMPT_WRITING
from agent.subagents import SubAgentEnum


class PermissionWritingAgent(RouteTaskAgent):
    """带权限的写作代理。

    与常规体系的 WritingAgent 结构一致，区别是它只会在调用方拥有
    `writing` 代理权限时被路由到。
    """

    def __init__(self):

        agent = create_agent(
            model=create_chat_model(),
            name=SubAgentEnum.WRITING.value,
            system_prompt=AGENT_PROMPT_WRITING,
            context_schema=AppAgentContext,
        )

        super().__init__(
            name=SubAgentEnum.WRITING.value,
            description=AGENT_DESCRIPTION_WRITING,
            agent=agent
        )
