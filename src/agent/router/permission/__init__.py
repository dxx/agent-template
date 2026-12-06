"""带权限的 Router Agent 体系。

与 `agent.router`（无权限的常规体系）并行存在，互不影响。
"""

from agent.router.permission.file_manager import PermissionFileManagerAgent
from agent.router.permission.greeting import PermissionGreetingAgent
from agent.router.permission.main import (
    create_permission_router_agent,
    get_permission_router_agent,
)
from agent.router.permission.research import PermissionResearchAgent
from agent.router.permission.review import PermissionReviewAgent
from agent.router.permission.user import PermissionUserAgent
from agent.router.permission.writing import PermissionWritingAgent

__all__ = [
    "PermissionFileManagerAgent",
    "PermissionGreetingAgent",
    "PermissionResearchAgent",
    "PermissionReviewAgent",
    "PermissionUserAgent",
    "PermissionWritingAgent",
    "create_permission_router_agent",
    "get_permission_router_agent",
]
