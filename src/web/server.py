from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware

from agent.memory import (
    close_checkpointer,
    close_store,
    init_checkpointer,
    init_store,
)
from config import get_settings
from exception import SystemException
from log import get_logger
from monitor import TracingMiddleware, close_tracing, init_tracing
from web.api import (
    health_router,
    main_chat_router,
    message_router,
    permission_chat_router,
    router_chat_router,
    router_permission_chat_router,
)
from web.middleware import AuthMiddleware, ChatMiddleware, PermissionMiddleware
from web.schemas import CODE_ERROR, CODE_VALIDATION_ERROR, ApiResult

logger = get_logger(__name__)

# 模块级加载：FastAPI app 实例化与 CORS 中间件配置依赖这些字段，
# 它们属于启动时确定的固定配置。
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """生命周期函数"""

    logger.info(
        "Application started...",
    )

    logger.info("app_env=%s", settings.app_env)

    # 初始化链路追踪
    # 如使用 langfuse 或自己的 TracerProvider，这里换掉
    init_tracing()

    # 初始化 Checkpointer
    await init_checkpointer()

    # 初始化 Store
    await init_store()

    # ====== 上面进入上下文，__aenter__ ======
    yield
    # ====== 下面退出上下文，__aexit__ ======

    logger.info("Application shutdown...")

    # 关闭 Checkpointer
    await close_checkpointer()

    # 关闭 Store
    await close_store()

    # 关闭链路追踪，导出未处理完的 span
    # 如使用 langfuse 或自己的 TracerProvider，这里换掉
    close_tracing()


app = FastAPI(
    title="agent-template",
    description="专用于 AI Agent 服务的项目模版",
    lifespan=lifespan,
    openapi_url=settings.openapi_url,
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc: StarletteHTTPException):
    error_detail = str(exc.detail)

    logger.error(
        "HTTP errors. detail=%s, path=%s",
        error_detail,
        request.url.path,
        exc_info=exc,
    )

    return PlainTextResponse(
        status_code=exc.status_code,
        media_type="application/json;charset=UTF-8",
        content=ApiResult(code=exc.status_code, message=error_detail).model_dump_json(),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = "Validation errors:"
    for error in exc.errors():
        errors += f"\nField: {error['loc']}, Error: {error['msg']}"

    logger.error(
        "Validation errors. erros=%s, path=%s",
        errors,
        request.url.path,
        exc_info=exc,
    )

    return PlainTextResponse(
        status_code=status.HTTP_200_OK,
        media_type="application/json;charset=UTF-8",
        content=ApiResult(code=CODE_VALIDATION_ERROR, message=errors).model_dump_json(),
    )


@app.exception_handler(SystemException)
async def system_exception_handler(request: Request, exc: SystemException):
    error_detail = str(exc.detail)
    logger.error(
        "System exception. detail=%s, path=%s",
        error_detail,
        request.url.path,
        exc_info=exc,
    )
    return PlainTextResponse(
        status_code=status.HTTP_200_OK,
        media_type="application/json;charset=UTF-8",
        content=ApiResult(code=CODE_ERROR, message=error_detail).model_dump_json(),
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    errors = str(exc)
    logger.error(
        "Unhandled exception. erros=%s, path=%s",
        errors,
        request.url.path,
        exc_info=exc,
    )
    return PlainTextResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        media_type="application/json;charset=UTF-8",
        content=ApiResult(code=CODE_ERROR, message=errors).model_dump_json(),
    )


# 先添加后执行
app.add_middleware(ChatMiddleware)
app.add_middleware(PermissionMiddleware)
app.add_middleware(AuthMiddleware)
# 在其它中间件之前创建 trace
app.add_middleware(TracingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(main_chat_router)
app.include_router(router_chat_router)
app.include_router(message_router)
app.include_router(permission_chat_router)
app.include_router(router_permission_chat_router)
