from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Response, Request
from fastapi import Response, Request, status
from fastapi.responses import PlainTextResponse

from web.schemas import ApiResult, CODE_VALIDATION_ERROR, AppState
from web.service.message_service import is_chat_id_exists


_NEED_CHAT_ID_PATHS = [
    "/chat/stream",
    "/router/chat/stream",
    "/permission/chat/stream",
    "/router/permission/chat/stream",
]


class ChatMiddleware(BaseHTTPMiddleware):
    """聊天对话中间件。处理 chat-id"""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path not in _NEED_CHAT_ID_PATHS:
            return await call_next(request)

        chat_id = request.headers.get("chat-id")

        if not chat_id:
            return _validation_error_response("缺少 chat-id 请求头")

        app_state: AppState = getattr(request.state, "app_state")
        if app_state:
            user_id = app_state.user_id
            if not await is_chat_id_exists(user_id, chat_id):
                return _validation_error_response("chat-id 无效")

        return await call_next(request)


def _validation_error_response(message: str) -> PlainTextResponse:
    return PlainTextResponse(
        status_code=status.HTTP_200_OK,
        media_type="application/json;charset=UTF-8",
        content=ApiResult(
                code=CODE_VALIDATION_ERROR, message=message
            ).model_dump_json(),
    )
