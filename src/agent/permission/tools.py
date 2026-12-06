"""工具访问权限。

权限通过运行上下文（`AppAgentContext`）传递，不使用全局变量保存「当前用户权限」
——主 Agent 是全局单例（`src/agent/subagents/main.py`），并发请求会互相串号。

权限模型分两层：

- **角色 → 权限标识**：由 `ROLE_PERMISSIONS` 声明角色拥有哪些权限
- **权限标识 → 工具名**：由 `PERMISSION_TOOLS` 声明某个权限对应哪些工具

接口层按角色解析出工具名集合，写入上下文的 `permission_tools`。
"""


# 权限标识 → 工具名集合
PERMISSION_TOOLS: dict[str, frozenset[str]] = {
    "fs:read": frozenset({"ls", "read_file"}),
    "fs:write": frozenset({"write_file", "edit_file"}),
    "user:read": frozenset({"get_user_info"}),
    "user:write": frozenset({"save_user_info"}),
    # MCP 工具名带 server 前缀（langchain_mcp_adapters 拼成 f"{server}_{tool}"），
    # 这里用 `*` 通配符表示前缀匹配，如 `arxiv_*` 匹配 `arxiv_search`。
    "mcp:arxiv": frozenset({"arxiv_*"}),
}


# 角色 → 权限标识集合。示例用途：生产环境应从可信的 token 解析角色，
# 不要直接采信客户端自带的角色标识。
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "guest": frozenset(),
    "reader": frozenset({"fs:read", "user:read"}),
    "writer": frozenset(
        {"fs:read", "fs:write", "user:read", "user:write"}
    ),
    "researcher": frozenset({"mcp:arxiv"}),
}


def resolve_permission_tools(role: str | None) -> frozenset[str]:
    """按角色解析可用的工具名集合。

    Args:
        role: 角色名。None 或未知角色返回空集合（最小权限）。

    Returns:
        工具名集合。
    """
    permissions = ROLE_PERMISSIONS.get(role or "guest", frozenset())

    tools: set[str] = set()
    for permission in permissions:
        tools.update(PERMISSION_TOOLS.get(permission, frozenset()))

    return frozenset(tools)
