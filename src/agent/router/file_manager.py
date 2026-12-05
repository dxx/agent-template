from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain.agents.middleware.types import AgentState

from agent.hitl import default_allowed_decisions, default_markdown_description_callable
from agent.hitl.actions import ACTION_WRITE_FILE
from agent.llm import create_chat_model
from agent.memory.context import AppAgentContext
from agent.middleware import RouteTaskAgent
from agent.prompts import AGENT_DESCRIPTION_FILE_MANAGER, AGENT_PROMPT_FILE_MANAGER
from agent.subagents import SubAgentEnum
from agent.tools import read_file, write_file


class FileManagerAgent(RouteTaskAgent):
    """路由编排使用的文件管理代理。"""

    def __init__(self):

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
                        },
                        "read_file": {
                            "allowed_decisions": default_allowed_decisions,
                            "description": "读取文件需要审批",
                        },
                    }
                )
            ],
        )
        
        super().__init__(
            name=SubAgentEnum.FILE_MANAGER.value,
            description=AGENT_DESCRIPTION_FILE_MANAGER,
            agent=agent
        )
