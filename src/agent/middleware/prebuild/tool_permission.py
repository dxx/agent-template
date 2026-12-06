"""工具权限中间件。

按当前请求用户的权限控制工具的使用，分两层配合：

1. **可见性**（`wrap_model_call`）：把无权使用的工具从模型可见的工具列表里移除。
   模型看不见 → 通常不会调用。

2. **强制点**（`wrap_tool_call`）：执行前再校验一次，防止模型凭历史消息或幻觉
   调用无权工具。拒绝时使用与「工具不存在」一致的措辞，避免向用户暴露权限差异。

注意：可见性只能约束「当前请求的工具列表」，无法约束模型从历史对话里学到的
工具名。若某工具同时配置了 HITL 审批，模型可能凭历史重新调用它，从而先触发
HITL 中断。为避免这种「无权限却弹审批」的情况，HITL 的 `interrupt_on` 应复用
同一个中间件实例的 `is_permitted` 作为 `when` 谓词：无权限的调用会跳过 HITL，
直接落到第 2 层被拒绝。复用实例可保证与强制点使用完全一致的规则（含
`allowed_tools`）。

通过 `allowed_tools` 指定不受权限控制的工具名；这些工具直接放行。
其余工具交给 `predicate` 判定：默认实现 `is_tool_permitted` 读取运行上下文中的
`permission_tools`（允许的工具名集合），支持 `name` 精确匹配和 `prefix*` 前缀匹配。
若使用方的权限体系不同，构造时传入自定义 `predicate` 即可，无需修改本中间件。

提示词里的工具说明由各个提供工具的中间件自己控制，本中间件不做处理。

中间件顺序：本中间件要放在 middleware 列表的**最后**（最内层），这样才能看到
所有中间件（含运行时动态注入工具的 MCPClientMiddleware）加工后的完整工具列表。
"""

from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypeAlias, override

from langchain.agents.middleware.types import (
    AgentMiddleware,
    ContextT,
    ModelRequest,
    ModelResponse,
    ResponseT,
    StateT,
)
from langchain.messages import ToolMessage
from langchain.tools.tool_node import ToolCallRequest
from langgraph.types import Command

# 拒绝时使用的措辞。刻意与 langgraph 的「工具不存在」提示保持一致
# （"Error: {tool} is not a valid tool."），模型会认为没有这个工具，
# 而不会转述成「你没有权限」，从而不向用户泄露权限信息。
_DEFAULT_DENY_MESSAGE = "Error: {name} is not a valid tool."

PermissionPredicate: TypeAlias = Callable[[str, Any], bool]
"""权限谓词：`(tool_name, context) -> bool`，`context` 为运行上下文对象。"""


def is_tool_permitted(tool_name: str, context: Any) -> bool:
    """默认权限谓词：从运行上下文判断工具是否允许使用。

    读取上下文中的 `permission_tools`（允许的工具名集合）：为 `None` 时
    不限制；否则支持 `name` 精确匹配和 `prefix*` 前缀匹配。

    Args:
        tool_name: 工具名。
        context: 运行上下文，读取其 `permission_tools` 字段。

    Returns:
        是否允许使用。
    """

    permission_tools = getattr(context, "permission_tools", None)
    if permission_tools is None:
        # 未提供权限工具集合，不限制
        return True

    return any(
        tool_name == allowed
        or (allowed.endswith("*") and tool_name.startswith(allowed[:-1]))
        for allowed in permission_tools
    )


class ToolPermissionMiddleware(AgentMiddleware[StateT, ContextT, ResponseT]):
    """工具权限中间件。"""

    def __init__(
        self,
        *,
        predicate: PermissionPredicate | None = None,
        allowed_tools: Sequence[str] | None = None,
        deny_message: str | None = None,
    ):
        """初始化工具权限中间件。

        Args:
            predicate: 权限谓词 `(tool_name, context) -> bool`。默认使用
                `is_tool_permitted`（读取上下文中的 `permission_tools`）。
                使用方权限体系不同时传入自定义谓词即可，无需修改本中间件。
            allowed_tools: 不受权限控制的工具名。这些工具直接放行，优先于
                `predicate` 判定。
            deny_message: 拒绝调用时抛出的错误信息模板，支持 `{name}` 占位符。
                默认伪装成「工具不存在」，避免向用户暴露权限差异。
        """
        self._predicate = predicate or is_tool_permitted
        self.allowed_tools = (
            list(allowed_tools) if allowed_tools is not None else None
        )
        self.deny_message = deny_message or _DEFAULT_DENY_MESSAGE

    # ---------------- 可见性 ----------------

    @override
    def wrap_model_call(
        self,
        request: ModelRequest[ContextT],
        handler: Callable[[ModelRequest[ContextT]], ModelResponse[ResponseT]],
    ) -> ModelResponse[ResponseT]:
        return handler(self._apply_permissions(request))

    @override
    async def awrap_model_call(
        self,
        request: ModelRequest[ContextT],
        handler: Callable[
            [ModelRequest[ContextT]], Awaitable[ModelResponse[ResponseT]]
        ],
    ) -> ModelResponse[ResponseT]:
        return await handler(self._apply_permissions(request))

    def _apply_permissions(
        self, request: ModelRequest[ContextT]
    ) -> ModelRequest[ContextT]:
        """把无权使用的工具从模型可见的工具列表里移除。"""

        context = request.runtime.context

        tools = [
            tool
            for tool in request.tools
            if self.is_permitted(getattr(tool, "name", ""), context)
        ]

        if len(tools) == len(request.tools):
            return request

        return request.override(tools=tools)

    # ---------------- 强制点 ----------------

    @override
    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        name = request.tool_call.get("name", "")
        if not self.is_permitted(name, request.runtime.context):
            raise PermissionError(self.deny_message.format(name=name))
        return handler(request)

    @override
    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        name = request.tool_call.get("name", "")
        if not self.is_permitted(name, request.runtime.context):
            raise PermissionError(self.deny_message.format(name=name))
        return await handler(request)

    # ---------------- 判定方法 ----------------

    def is_permitted(self, tool_name: str, context: ContextT | None) -> bool:
        """判断工具在当前运行上下文中是否允许使用。

        先检查 `allowed_tools` 放行名单，再交给注入的 `predicate`。同时供
        本中间件与 HITL 的 `when` 谓词复用，保证两层判定一致。
        """

        if self.allowed_tools is not None and tool_name in self.allowed_tools:
            return True

        return self._predicate(tool_name, context)
