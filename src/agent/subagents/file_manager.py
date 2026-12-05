from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware.types import AgentState

from agent.hitl import default_allowed_decisions, default_markdown_description_callable
from agent.hitl.actions import ACTION_WRITE_FILE
from agent.llm import create_chat_model
from agent.memory import AppAgentContext
from agent.middleware import (
    FilesystemMiddleware,
    HumanInTheLoopMiddleware,
    SubTaskAgent,
)
from agent.prompts import AGENT_DESCRIPTION_FILE_MANAGER, AGENT_PROMPT_FILE_MANAGER
from agent.subagents import SubAgentEnum


class FileManagerAgent(SubTaskAgent):

    def __init__(self):
        
        agent = create_agent(
            model=create_chat_model(enable_thinking=False),
            name=SubAgentEnum.FILE_MANAGER.value,
            system_prompt=AGENT_PROMPT_FILE_MANAGER,
            context_schema=AppAgentContext,
            middleware=[
                # 支持文件系统工具。作为示例使用，本机部署时使用
                FilesystemMiddleware(isolate_by_user_id=True),
                HumanInTheLoopMiddleware[AgentState[Any], AppAgentContext, Any](
                    interrupt_on={
                        ACTION_WRITE_FILE: {
                            # 可选的审批
                            "allowed_decisions": default_allowed_decisions,
                            # 审批描述
                            "description": default_markdown_description_callable
                        },
                        "read_file": {
                            # 可选的审批
                            "allowed_decisions": default_allowed_decisions,
                            # 审批描述
                            "description": "读取文件需要审批"
                        },
                    }
                )
            ]
        )
        
        super().__init__(
            name=SubAgentEnum.FILE_MANAGER.value,
            description=AGENT_DESCRIPTION_FILE_MANAGER,
            agent=agent
        )
