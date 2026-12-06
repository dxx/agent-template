from pathlib import Path
from typing import Any

from langchain.agents import AgentState, create_agent

from agent.llm import create_chat_model
from agent.memory.context import AppAgentContext
from agent.memory.state import AppAgentState
from agent.middleware import RouteTaskAgent, ToolPermissionMiddleware
from agent.middleware.prebuild.skills import SkillsMiddleware
from agent.prompts import AGENT_DESCRIPTION_GREETING, AGENT_PROMPT_GREETING
from agent.skills import DirectorySkillLoader
from agent.subagents import SubAgentEnum
from agent.tools import greet


class PermissionGreetingAgent(RouteTaskAgent):
    """带权限的问候代理。

    通过 `SkillsMiddleware` 动态加载 `greet` 工具，`ToolPermissionMiddleware`
    放在最后，按上下文中的 `permission_tools` 过滤该工具。
    """

    def __init__(self):
        # 寻找项目 src 目录
        project_root = Path(__file__).resolve().parent.parent.parent.parent
        skill_dir = project_root.joinpath("skills")

        agent = create_agent(
            model=create_chat_model(enable_thinking=False),
            name=SubAgentEnum.GREETING.value,
            system_prompt=AGENT_PROMPT_GREETING,
            context_schema=AppAgentContext,
            # 子代理需要访问 state 时配置
            state_schema=AppAgentState,
            middleware=[
                # 安装 skills 中间件，使用 greeting skill 时动态加载 greet 工具
                SkillsMiddleware(
                    loader=DirectorySkillLoader([str(skill_dir)]),
                    grouped_tools={
                        "greeting": [greet]
                    },
                ),
                # 工具权限过滤。必须放在最后，才能看到 SkillsMiddleware
                # 动态注入的 greet 工具。
                # load_skill / read_source_file 是技能系统的基础工具，需始终放行，
                # 否则模型无法加载和读取技能；greet 作为示例工具也直接放行，
                # 其余工具仍按上下文中的 permission_tools 判定。
                ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any](
                    allowed_tools=["load_skill", "read_source_file", "greet"],
                ),
            ],
        )

        super().__init__(
            name=SubAgentEnum.GREETING.value,
            description=AGENT_DESCRIPTION_GREETING,
            agent=agent,
        )
