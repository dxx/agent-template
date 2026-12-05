"""审批动作的 Markdown 渲染。

`_md` 是通用的 Markdown 生成器：标题 + 说明 + 字段列表，与具体工具无关。
每个动作一个处理函数（模块级全局变量，变量名即动作名），负责把该动作的
参数翻译成字段列表，再交给 `_md` 渲染成审批内容。
"""

import json
from collections.abc import Callable
from typing import Any, TypeAlias

# 字段值的最大展示长度，超出截断
_MAX_VALUE_LENGTH = 500

# 超过该长度的值改用代码块展示
_CODE_BLOCK_THRESHOLD = 60


ACTION_WRITE_FILE = "write_file"
"""写入文件动作名。与工具名一致。"""


ActionHandle: TypeAlias = Callable[[dict[str, Any]], str]
"""动作处理函数：把动作参数渲染成审批 Markdown。"""


def _md(
    title: str,
    description: str,
    fieldlist: list[tuple[str, Any]],
    note: str | None = None,
) -> str:
    """生成 Markdown 审批内容（通用格式）。

    Args:
        title: 标题。
        description: 说明文字。
        fieldlist: 字段列表，元素为 (字段名, 字段值)。值为 None 的字段会跳过。
        note: 补充说明，可选。渲染为引用块并放在内容最后。

    Returns:
        Markdown 文本。字段列表为空时只输出标题和说明。
    """

    blocks: list[str] = [f"### {title}"]

    if description:
        blocks.append(description)

    for name, value in fieldlist:
        if value is None:
            continue
        blocks.append(_md_field(name, value))

    if note:
        blocks.append("\n".join(f"> {line}" for line in note.splitlines()))

    return "\n\n".join(blocks)


def _md_field(name: str, value: Any) -> str:
    """渲染单个字段。

    短值用行内格式；多行值或长值单独用代码块展示，避免撑爆表格。
    """

    text = _format_value(value)

    if "\n" in text or len(text) > _CODE_BLOCK_THRESHOLD:
        return f"- **{name}**\n\n{_code_block(text)}"

    return f"- **{name}**: {text}"


def _format_value(value: Any) -> str:
    """把任意值转成展示文本，过长时截断。"""

    if isinstance(value, bool):
        return "是" if value else "否"

    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, indent=2)
    else:
        text = str(value)

    if len(text) > _MAX_VALUE_LENGTH:
        text = f"{text[:_MAX_VALUE_LENGTH]}\n…（已截断，共 {len(text)} 字符）"

    return text


def _code_block(text: str) -> str:
    """把文本包成 Markdown 代码块。内容里含围栏时自动加长围栏。"""

    fence = "```"
    while fence in text:
        fence += "`"

    return f"{fence}text\n{text}\n{fence}"


def handle_write_file(args: dict[str, Any]) -> str:
    """写入文件的审批内容。"""
    return _md(
        title="写入文件需要审批",
        description="即将写入文件，请确认文件路径与内容。",
        fieldlist=[
            ("文件路径", args.get("file_path")),
            ("文件内容", args.get("content")),
        ],
    )


ACTION_HANDLES: dict[str, ActionHandle] = {
    ACTION_WRITE_FILE: handle_write_file,
}
"""动作名 → 动作处理函数。未登记的动作走通用渲染。"""


def render_action_markdown(action_name: str, args: dict[str, Any]) -> str:
    """渲染审批用的 Markdown 内容。

    按动作名取对应的 action_handle 处理参数并渲染；未登记的动作按原始参数
    做通用渲染。

    Args:
        action_name: 动作名称（通常就是工具名）。
        args: 动作参数。

    Returns:
        Markdown 文本。
    """
    handle = ACTION_HANDLES.get(action_name)

    if handle is None:
        return _md(
            title="执行操作",
            description=f"即将执行 `{action_name}`，请确认。",
            fieldlist=list(args.items()),
        )

    return handle(args)
