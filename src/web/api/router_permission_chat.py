"""带权限的路由对话接口。

与 `web.api.router_chat`（无权限）并行存在。

权限来源：请求头 `user-role`。支持逗号分隔的多个角色（如 `reader,writer`），
各角色权限取并集。**示例用途**——生产环境应从可信的签名 token
里解析角色与权限，不能采信客户端自带的角色标识。
"""

from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Body, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from web.schemas import AppState, ChatResponse, RouterChatRequest
from web.service.router_permission_chat_service import router_permission_chat_response

router = APIRouter()


@router.post(
    "/router/permission/chat/stream",
    response_class=EventSourceResponse,
    response_model=ChatResponse,
)
async def router_permission_chat_stream(
    request: Request,
    chat_request: Annotated[RouterChatRequest, Body(description="路由对话请求参数")],
) -> AsyncIterable[ServerSentEvent]:
    """带权限的路由 Agent 流式对话接口"""

    app_state: AppState = getattr(request.state, "app_state")

    async for response in router_permission_chat_response(app_state, chat_request):
        yield ServerSentEvent(data=response)
