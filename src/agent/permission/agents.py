"""子 agent 权限。

与 `agent.permission.tools`（工具权限）并列，这里声明「哪些子 agent 可以被
调度」。两种模式各有一套 agent 集合，因此各有一张角色表：

- sub-agent 体系：`/permission/chat/stream`，agent 来自 `agent.subagents.permission`
- router 体系：`/router/permission/chat/stream`，agent 来自 `agent.router.permission`

角色名沿用工具权限的角色（`guest` / `reader` / `writer` / `researcher`），
router 体系额外提供 `reviewer`。

角色支持逗号分隔的多个角色（如 `reader,writer`），各角色的 agent 集合取并集。

权限通过运行上下文（`AppAgentContext.permission_agents`）传递，不使用全局变量
保存「当前用户权限」——主 Agent 是全局单例（`src/agent/subagents/main.py`），
并发请求会互相串号。
"""

from collections.abc import Iterable

from agent.permission.roles import parse_roles


# sub-agent 体系：角色 → 可用 agent 名集合
ROLE_AGENTS: dict[str, frozenset[str]] = {
    "guest": frozenset(),
    "reader": frozenset({"file_manager", "greeting"}),
    "writer": frozenset({"file_manager", "greeting", "user"}),
    "researcher": frozenset({"research", "greeting"}),
}


# router 体系：角色 → 可用 agent 名集合
ROLE_ROUTER_AGENTS: dict[str, frozenset[str]] = {
    "guest": frozenset(),
    "reader": frozenset({"file_manager", "greeting", "review"}),
    "writer": frozenset({"file_manager", "greeting", "writing"}),
    "researcher": frozenset({"research", "greeting"}),
    "reviewer": frozenset({"review", "greeting"}),
}


def resolve_permission_agents(role: str | Iterable[str] | None) -> frozenset[str]:
    """按角色解析 sub-agent 体系可用的 agent 名集合。

    支持逗号分隔的多个角色（如 `reader,writer`），各角色的 agent 集合取并集。

    Args:
        role: 角色名或角色集合。None、空值或未知角色返回空集合（最小权限）。

    Returns:
        agent 名集合。
    """

    agents: set[str] = set()
    for name in parse_roles(role):
        agents.update(ROLE_AGENTS.get(name, frozenset()))

    return frozenset(agents)


def resolve_router_agents(role: str | Iterable[str] | None) -> frozenset[str]:
    """按角色解析 router 体系可用的 agent 名集合。

    支持逗号分隔的多个角色（如 `reader,writer`），各角色的 agent 集合取并集。

    Args:
        role: 角色名或角色集合。None、空值或未知角色返回空集合（最小权限）。

    Returns:
        agent 名集合。
    """

    agents: set[str] = set()
    for name in parse_roles(role):
        agents.update(ROLE_ROUTER_AGENTS.get(name, frozenset()))

    return frozenset(agents)
