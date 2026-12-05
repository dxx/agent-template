import uuid
from agent.memory.namespace import PREFIX

def generate_chat_id() -> str:
    """生成对话 ID"""
    return f"chat_{str(uuid.uuid4())}"

def format_thread_id(user_id: str, chat_id: str) -> str:
    """格式化线程 ID。使用 PREFIX 前缀隔离。

    直接拼接 user_id 与 chat_id，并在每个值后面附上该值的长度，
    真实值与长度之间用 `|` 分隔，user_id 与 chat_id 之间仍用 `_` 分隔。

    长度后置让编码保持单射：即使值本身含有 `_` 或 `|`，不同 (user_id, chat_id)
    组合也不会拼出同一个 ID，避免不同用户的会话落到同一个 thread 上互相串号。
    """
    return f"{PREFIX}_{user_id}|{len(user_id)}_{chat_id}|{len(chat_id)}"
