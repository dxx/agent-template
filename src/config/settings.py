import os
import threading
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from config.constants import PROJECT_ROOT
from config.types import AppEnv, ModelProvider, MemoryBackend

_app_env = os.getenv("APP_ENV")

if not _app_env:
    os.environ["APP_ENV"] = AppEnv.DEV.value
    _app_env = AppEnv.DEV.value

_app_env = _app_env.strip()

if _app_env not in (item.value for item in AppEnv):
    raise ValueError("APP_ENV is incorrect")


class Settings(BaseSettings):
    app_env: str
    app_id: str = Field(validation_alias="APP_ID")
    app_host: str = Field(default="127.0.0.1", validation_alias="APP_HOST")
    app_port: int = Field(default=8000, validation_alias="APP_PORT")

    log_level: str = Field(default="info", validation_alias="LOG_LEVEL")
    log_handlers: list[str] = Field(default=["console"], validation_alias="LOG_HANDLERS")
    log_format_type: str = Field(default="text", validation_alias="LOG_FORMAT_TYPE")
    log_file: str = Field(default="logs/app.log", validation_alias="LOG_FILE")

    cors_allow_origins: list[str] = Field(default_factory=list, validation_alias="CORS_ALLOW_ORIGINS")
    cors_allow_credentials: bool = Field(default=False, validation_alias="CORS_ALLOW_CREDENTIALS")

    openapi_url: str = Field(default="/openapi.json", validation_alias="OPENAPI_URL")

    openai_provider: ModelProvider = Field(validation_alias="OPENAI_PROVIDER")
    openai_base_url: str = Field(validation_alias="OPENAI_BASE_URL")
    openai_api_key: str = Field(validation_alias="OPENAI_API_KEY")
    openai_model: str = Field(validation_alias="OPENAI_MODEL")
    openai_temperature: float = Field(
        default=0.7, validation_alias="OPENAI_TEMPERATURE"
    )

    # 生产环境使用非内存的记忆后端，如 postgres
    memory_backend: MemoryBackend = Field(default="memory", validation_alias="MEMORY_BACKEND")

    postgres_memory_conn_str: str = Field(default="", validation_alias="POSTGRES_MEMORY_CONN_STR")

    model_config = SettingsConfigDict(
        env_file=[PROJECT_ROOT / ".env", PROJECT_ROOT / f".env.{_app_env}"],
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )


# 当前生效的配置版本号，每次 reload 递增，作为 lru_cache 的缓存键
_settings_version = 0

# 串行化 reload，避免并发 reload 互相覆盖版本号
_reload_lock = threading.Lock()


@lru_cache
def _load_settings(version: int) -> Settings:
    return Settings(app_env=_app_env)  # type: ignore[call-issue]


def get_settings() -> Settings:
    return _load_settings(_settings_version)


def reload_settings() -> Settings:
    global _settings_version

    with _reload_lock:
        new_version = _settings_version + 1
        # 先构建成功再切换版本号：构建失败会抛异常，旧配置继续生效，运行时不受影响
        new_settings = _load_settings(new_version)
        _settings_version = new_version
        return new_settings
