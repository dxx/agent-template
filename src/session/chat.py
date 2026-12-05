import hashlib
import uuid

from agent.memory.namespace import PREFIX


# sha256 十六进制保留长度。32 个十六进制字符 = 128 bit，
# 碰撞概率可忽略；再长只会徒增存储与索引开销。
_HASH_LENGTH = 32


def generate_chat_id() -> str:
    """生成对话 ID"""
    return f"chat_{str(uuid.uuid4())}"


def _encode_thread_key(user_id: str, chat_id: str) -> str:
    """无歧义编码 (user_id, chat_id)。

    长度后置保证编码是单射：不同组合不会得到相同字符串，
    因此后续再做哈希也不会把两个不同会话合并到同一个 thread。
    """
    return f"{user_id}|{len(user_id)}_{chat_id}|{len(chat_id)}"


def format_thread_id(user_id: str, chat_id: str) -> str:
    """格式化线程 ID。使用 PREFIX 前缀隔离。

    对无歧义编码后的结果取 sha256 并保留 32 位十六进制：
    - 长度固定 47 字符，不会超过 Postgres 主键 btree 的索引行上限
    - 输出只含 [0-9a-f]，对 Redis key / 日志 / 文件名都安全
    - 不落 user_id 明文
    - 不同 (user_id, chat_id) 必然得到不同 ID，避免会话互相串号
    """
    raw = _encode_thread_key(user_id, chat_id).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    return f"{PREFIX}_{digest[:_HASH_LENGTH]}"
