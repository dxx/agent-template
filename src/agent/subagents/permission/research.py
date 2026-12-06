from pathlib import Path
from typing import Any

from langchain.agents import AgentState, create_agent

from agent.llm import create_chat_model
from agent.memory import AppAgentContext
from agent.middleware import MCPClientMiddleware, SubTaskAgent, ToolPermissionMiddleware
from agent.prompts import AGENT_DESCRIPTION_RESEARCH, AGENT_PROMPT_RESEARCH
from agent.subagents import SubAgentEnum


class PermissionResearchAgent(SubTaskAgent):
    """带工具权限的研究代理。

    与常规体系的 ResearchAgent 结构一致，区别是多挂了
    `ToolPermissionMiddleware`：无权使用的 MCP 工具不会出现在模型可见的
    工具列表和提示词里。
    """

    def __init__(self):
        agent = create_agent(
            model=create_chat_model(),
            name=SubAgentEnum.RESEARCH.value,
            system_prompt=AGENT_PROMPT_RESEARCH,
            context_schema=AppAgentContext,
            middleware=[
                # 安装 MCP 中间件
                MCPClientMiddleware(
                    mcp_config={
                        # ArXiv AI搜索服务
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
                # 工具权限过滤。必须放在最后：这样才能看到所有中间件
                # （含运行时动态注入工具的 MCPClientMiddleware）加工后的完整工具列表
                ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any](),
            ],
        )

        super().__init__(
            name=SubAgentEnum.RESEARCH.value,
            description=AGENT_DESCRIPTION_RESEARCH,
            agent=agent,
        )
