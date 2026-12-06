from dataclasses import dataclass


@dataclass
class AppState:
    user_id: str
    chat_id: str

    permission_tools: set[str] | None = None
    """允许使用的工具名集合。None 表示不限制。"""

    permission_agents: set[str] | None = None
    """允许调用的子 agent 名集合。None 表示不限制。"""
