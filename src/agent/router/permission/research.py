from pathlib import Path
from typing import Any

from langchain.agents import AgentState, create_agent

from agent.llm import create_chat_model
from agent.memory.context import AppAgentContext
from agent.middleware import RouteTaskAgent, ToolPermissionMiddleware
from agent.middleware.prebuild.mcp_client import MCPClientMiddleware
from agent.prompts import AGENT_DESCRIPTION_RESEARCH, AGENT_PROMPT_RESEARCH
from agent.subagents import SubAgentEnum


class PermissionResearchAgent(RouteTaskAgent):
    """带权限的研究代理。

    与常规体系的 ResearchAgent 结构一致，区别是多挂了
    `ToolPermissionMiddleware`：无权使用的 MCP 工具不会出现在模型可见的
    工具列表里。
    """

    def __init__(self):

        agent = create_agent(
            model=create_chat_model(),
            name=SubAgentEnum.RESEARCH.value,
            system_prompt=AGENT_PROMPT_RESEARCH,
            context_schema=AppAgentContext,
            middleware=[
                MCPClientMiddleware(
                    mcp_config={
                        "arxiv": {
                            "transport": "stdio",
                            "command": "uvx",
                            "args": [
                                "--from",
                                "arxiv-mcp-server==0.8.2",
                                "arxiv-mcp-server",
                                "--storage-path",
                                f"{Path.cwd()}/arxiv/paper",
                            ],
                        }
                    }
                ),
                # 工具权限过滤。必须放在最后，才能看到 MCPClientMiddleware
                # 动态注入的工具
                ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any](),
            ],
        )

        super().__init__(
            name=SubAgentEnum.RESEARCH.value,
            description=AGENT_DESCRIPTION_RESEARCH,
            agent=agent
        )
