"""带工具权限的 Agent 体系。

与 `agent.subagents`（无权限的常规体系）并行存在，互不影响。
"""

from agent.subagents.permission.file_manager import PermissionFileManagerAgent
from agent.subagents.permission.greeting import PermissionGreetingAgent
from agent.subagents.permission.main import (
    create_permission_main_agent,
    get_permission_main_agent,
)
from agent.subagents.permission.research import PermissionResearchAgent
from agent.subagents.permission.user import PermissionUserAgent

__all__ = [
    "PermissionFileManagerAgent",
    "PermissionGreetingAgent",
    "PermissionResearchAgent",
    "PermissionUserAgent",
    "create_permission_main_agent",
    "get_permission_main_agent",
]
