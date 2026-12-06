"""访问权限。

权限通过运行上下文（`AppAgentContext`）传递，不使用全局变量保存「当前用户权限」
——主 Agent 是全局单例，并发请求会互相串号。

权限分两类，各自一张角色表：

- **工具权限**（`agent.permission.tools`）：角色 → 权限标识 → 工具名集合，
  由 `ToolPermissionMiddleware` 落实
- **代理权限**（`agent.permission.agents`）：角色 → 代理名集合，
  由 `SubAgentMiddleware` / `RouteAgentMiddleware` 落实
"""
