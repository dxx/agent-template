"""任务代理基类。

`代理包装类，持有代理名称、描述和实际执行任务的 Runnable。

`TaskAgent` 的 `agent` 参数需要支持 `context` 参数，常见的几种：

- LangGraph 编译后的 `CompiledStateGraph`
- LangGraph `Pregel` 实例
- LangChain `create_agent` 创建的 agent
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.runnables import Runnable, RunnableConfig
from langgraph.types import Command

AgentPredicate = Callable[[str, Any], bool]
"""agent 权限谓词：`(agent_name, context) -> bool`。"""

# 拒绝时使用的措辞。刻意伪装成「代理不存在」，避免向用户暴露权限差异。
_DEFAULT_DENY_MESSAGE = "Error: unknown agent: {name}"


class TaskAgent:
    """任务代理基类。

    包装一个可执行的任务代理，提供名称、描述和统一的调用入口。

    Attributes:
        name: 代理名称。供调度方（如 task / route 工具）选择代理使用。
        description: 代理描述。说明该代理适合处理什么任务，供模型判断是否调用。
    """

    def __init__(
        self,
        *,
        name: str,
        description: str,
        agent: Runnable[Any, Any]
    ):
        """初始化任务代理。

        Args:
            name: 代理名称。
            description: 代理描述。
            agent: 实际执行任务的代理。必须支持 `context` 参数，通常是：

                - LangGraph 编译后的 `CompiledStateGraph`
                - LangGraph `Pregel` 实例
                - LangChain `create_agent` 创建的 agent
        """
        self.name = name
        self.description = description
        self._agent = agent

    def get_name(self) -> str:
        return self.name

    def get_description(self) -> str:
        return self.description

    def get_agent(self) -> Runnable[Any, Any]:
        return self._agent

    def invoke(
        self,
        input: dict[str, Any] | Command[Any] | None,
        config: RunnableConfig | None = None,
        *,
        context: Any | None = None,
        **kwargs: Any,
    ) -> dict[str, Any] | Any:
        return self._agent.invoke(
            input,
            config=config,
            context=context,
            **kwargs,
        )

    async def ainvoke(
        self,
        input: dict[str, Any] | Command[Any] | None,
        config: RunnableConfig | None = None,
        *,
        context: Any | None = None,
        **kwargs: Any,
    ) -> dict[str, Any] | Any:
        return await self._agent.ainvoke(
            input,
            config=config,
            context=context,
            **kwargs,
        )


def is_agent_permitted(agent_name: str, context: Any) -> bool:
    """默认 agent 权限谓词：从运行上下文判断 agent 是否允许使用。

    读取上下文中的 `permission_agents`（允许的 agent 名集合），为 `None` 时
    不限制。

    Args:
        agent_name: agent 名称。
        context: 运行上下文，读取其 `permission_agents` 字段。

    Returns:
        是否允许使用。
    """

    agents = getattr(context, "permission_agents", None)
    if agents is None:
        # 未提供权限 agent 集合，不限制
        return True

    return agent_name in agents


@dataclass(frozen=True)
class AgentPermissionPolicy:
    """子 agent 权限策略。

    由调度方（`SubAgentMiddleware` / `RouteAgentMiddleware`）持有，可见性过滤
    与执行前兜底共用同一个 `is_permitted`，避免两处判定分叉。
    """

    predicate: AgentPredicate | None = None
    """权限谓词。为 `None` 时使用默认实现 `is_agent_permitted`。"""

    allowed_agents: frozenset[str] = frozenset()
    """无条件放行的 agent 名。"""

    deny_message: str | None = None
    """拒绝调用时抛出的错误信息模板，支持 `{name}` 占位符。"""

    def is_permitted(self, agent_name: str, context: Any) -> bool:
        """判断 agent 在当前运行上下文中是否允许使用。"""

        if agent_name in self.allowed_agents:
            return True

        predicate = self.predicate or is_agent_permitted
        return predicate(agent_name, context)

    def build_deny_message(self, agent_name: str) -> str:
        """生成拒绝信息。"""

        return (self.deny_message or _DEFAULT_DENY_MESSAGE).format(
            name=agent_name
        )
