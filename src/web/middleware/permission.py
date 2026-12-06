from fastapi import Response, Request
from starlette.middleware.base import BaseHTTPMiddleware

from agent.permission.agents import (
    resolve_permission_agents,
    resolve_router_agents,
)
from agent.permission.tools import resolve_permission_tools
from log import get_logger
from web.schemas import AppState

logger = get_logger(__name__)

# 路径 → 代理权限解析方式。sub-agent 体系与 router 体系的代理集合不同，
# 各用一张角色表。
_PERMISSION_PATHS = {
    "/permission/chat/stream": resolve_permission_agents,
    "/router/permission/chat/stream": resolve_router_agents,
}


class PermissionMiddleware(BaseHTTPMiddleware):
    """工具与代理权限中间件。

    根据用户角色解析工具权限与代理权限，并注入请求状态。
    角色来自请求头 `user-role`，支持逗号分隔的多个角色（如 `reader,writer`），
    各角色的权限取并集。
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        resolve_agents = _PERMISSION_PATHS.get(request.url.path)
        if resolve_agents is None:
            return await call_next(request)

        app_state: AppState | None = getattr(request.state, "app_state", None)
        if app_state:
            # 示例：角色来自请求头，生产环境应从 token 解析
            # 支持逗号分隔的多个角色，如 "reader,writer"，由 resolve_* 内部拆分并取并集
            role = request.headers.get("user-role")
            permission_tools = resolve_permission_tools(role)
            permission_agents = resolve_agents(role)

            logger.info(
                "permission chat role=%s tools=%s agents=%s",
                role,
                sorted(permission_tools),
                sorted(permission_agents),
            )

            app_state.permission_tools = set(permission_tools)
            app_state.permission_agents = set(permission_agents)

        return await call_next(request)
