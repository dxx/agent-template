from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Response, Request

from agent.permission.tools import resolve_permission_tools
from log import get_logger
from web.schemas import AppState

logger = get_logger(__name__)

_PERMISSION_PATHS = [
    "/permission/chat/stream",
]


class PermissionMiddleware(BaseHTTPMiddleware):
    """工具权限中间件。根据用户角色解析工具权限并注入请求状态。"""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path not in _PERMISSION_PATHS:
            return await call_next(request)

        app_state: AppState | None = getattr(request.state, "app_state", None)
        if app_state:
            # 示例：角色来自请求头，生产环境应从 token 解析
            role = request.headers.get("user-role")
            permission_tools = resolve_permission_tools(role)

            logger.info(
                "permission chat role=%s tools=%s",
                role,
                sorted(permission_tools),
            )

            app_state.permission_tools = set(permission_tools)

        return await call_next(request)
