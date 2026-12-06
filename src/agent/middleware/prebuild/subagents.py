"""Sub Agent 中间件
使用一个 task 工具分发任务给子 Agent 执行任务
"""
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, override, Annotated
from langchain.messages import ToolMessage
from langgraph.types import Command
from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.runnables import Runnable
from langchain_core.tools import StructuredTool
from langchain.tools import ToolRuntime
from langchain_core.messages import (
    SystemMessage,
    ToolMessage
)
from langchain.agents.middleware.types import (
    AgentMiddleware,
    AgentState,
    ContextT,
    ResponseT,
    StateT,
)

from agent.middleware.prebuild.task_agent import AgentPermissionPolicy, TaskAgent
from log import get_logger

logger = get_logger(__name__)

SUB_AGENT_CALLS_KEY = "sub_agent_calls"

_EXCLUDED_STATE_KEYS = {"messages", "structured_response"}

_TASK_TOOL_NAME = "task"

_TASK_SYSTEM_PROMPT = """
## Task(子代理生成)

你可以使用 `task` 工具来启动处理独立任务的短期子代理。这些代理是短暂的——它们只在任务的持续时间内存在，并返回单个结果。

**何时使用:**
- 当一个任务复杂且多步骤，并且可以单独完全委派时
- 当一个任务独立于其他任务并且可以并行运行时
- 当你只关心子代理的输出，而不关心中间步骤时

**Task 工具重要使用说明:**
- 尽量将任务并行化。在一个 tool_calls 中包含多个任务
- 无论何时，只要步骤是独立的，就可以并行启动任务以更快的完成它们，为用户节省时间，这一点非常重要
"""

_TASK_TOOL_DESCRIPTION = """
运行一个子代理来执行任务

可用的代理:
{available_agents}

## 说明
1. 当使用这个工具的时候，必须指定一个代理名称去选择要执行的代理
2. `task_input` 参数必须是完整、自包含的任务描述，包含执行任务所需的全部上下文
3. 当代理执行完成后会返回一个文本消息，消息对用户是不可见的，为了告诉用户结果，你需要总结内容然后回复用户
4. 为了提高性能，尽可能的使用多个代理。在单个消息中使用多种用途的工具
"""

class SubTaskAgent(TaskAgent):
    """SubTaskAgent 基类。"""

    def __init__(self, *, name: str, description: str, agent: Runnable[Any, Any]):
        super().__init__(name=name, description=description, agent=agent)


class SubAgentMiddleware(AgentMiddleware[StateT, ContextT, ResponseT]):
    def __init__(
            self,
            sub_agents: Sequence[SubTaskAgent],
            system_prompt: str | None = _TASK_SYSTEM_PROMPT,
            *,
            agent_permission: AgentPermissionPolicy | None = None
        ):
        """初始化 Sub Agent 中间件。

        Args:
            sub_agents: 可被 `task` 工具调度的子代理列表。每个子代理必须实现
                `get_name()` 和 `get_description()`。
            system_prompt: 注入到模型系统提示词中的子代理使用说明。传入 `None` 时，
                不追加子代理调度提示词，但仍会注册 `task` 工具。
            agent_permission: 子代理权限策略。传入时按权限过滤可见的代理清单，
                并在调用前做兜底校验。为 `None` 时不做任何限制。
        """
        self.sub_agents = list(sub_agents)
        self.system_prompt = system_prompt
        self.agent_permission = agent_permission
        self.tools = [
            _create_task_tool(
                sub_agents,
                _TASK_TOOL_NAME,
                agent_permission=agent_permission,
            )
        ]

    @override
    def wrap_model_call(
        self,
        request: ModelRequest[ContextT],
        handler: Callable[[ModelRequest[ContextT]], ModelResponse[ResponseT]]
    ) -> ModelResponse[ResponseT]:
        override_request = self._build_overridden_request(request)
        override_request = self._apply_agent_permission(override_request)
        return handler(override_request)

    @override
    async def awrap_model_call(
        self,
        request: ModelRequest[ContextT],
        handler: Callable[[ModelRequest[ContextT]], Awaitable[ModelResponse[ResponseT]]]
    ) -> ModelResponse[ResponseT]:
        override_request = self._build_overridden_request(request)
        override_request = self._apply_agent_permission(override_request)
        return await handler(override_request)

    def _build_overridden_request(self, request: ModelRequest[ContextT]) -> ModelRequest[ContextT]:
        if not self.system_prompt:
            return request
        new_content = list(
            request.system_message.content_blocks if request.system_message else []
        ) + [{"type": "text", "text": "\n\n" + self.system_prompt}]
        new_system_message = SystemMessage(content_blocks=new_content)
        return request.override(system_message=new_system_message)

    def _apply_agent_permission(
        self, request: ModelRequest[ContextT]
    ) -> ModelRequest[ContextT]:
        """按权限裁剪 `task` 工具描述里的代理清单。

        模型只应看到有权调用的代理；一个都无权时直接移除 `task` 工具，
        让模型连调度入口都看不到。
        """

        if self.agent_permission is None:
            return request

        context = request.runtime.context

        permitted = [
            sub_agent
            for sub_agent in self.sub_agents
            if self.agent_permission.is_permitted(sub_agent.get_name(), context)
        ]

        if not permitted:
            return request.override(
                tools=[
                    tool
                    for tool in request.tools
                    if _get_tool_name(tool) != _TASK_TOOL_NAME
                ]
            )

        description = build_task_tool_description(permitted)
        return request.override(
            tools=[
                _with_tool_description(tool, description)
                if _get_tool_name(tool) == _TASK_TOOL_NAME
                else tool
                for tool in request.tools
            ]
        )


def build_task_tool_description(sub_agents: Sequence[SubTaskAgent]) -> str:
    """生成 `task` 工具描述。

    Args:
        sub_agents: 出现在描述里的子代理列表。

    Returns:
        工具描述文本。
    """

    descriptions = [
        f"- {sub_agent.get_name()}: {sub_agent.get_description()}"
        for sub_agent in sub_agents
    ]
    return _TASK_TOOL_DESCRIPTION.format(
        available_agents="\n".join(descriptions)
    )


def _get_tool_name(tool: Any) -> str:
    """取工具名。工具可能是 `BaseTool`，也可能是字典形式的工具定义。"""

    if isinstance(tool, dict):
        return str(tool.get("name", ""))
    return str(getattr(tool, "name", ""))


def _with_tool_description(tool: Any, description: str) -> Any:
    """替换工具描述。保留工具的其它定义。"""

    if isinstance(tool, dict):
        new_tool = dict(tool)
        new_tool["description"] = description
        return new_tool
    return tool.model_copy(update={"description": description})


def _create_task_tool(
    sub_agents: Sequence[SubTaskAgent],
    tool_name: str,
    *,
    agent_permission: AgentPermissionPolicy | None = None,
) -> StructuredTool:
    """创建 Task 工具"""

    if not sub_agents:
        raise ValueError("sub_agents is not empty")
    
    _subagent_registry: dict[str, SubTaskAgent] = {}

    def _register_subagent(sub_agent: SubTaskAgent):
        """注册 SubTaskAgent"""
        agent_name = sub_agent.get_name()
        if agent_name in _subagent_registry:
            raise ValueError(f"Duplicate agent: {agent_name}")
        _subagent_registry[agent_name] = sub_agent

    def _get_subagent(agent_name: str) -> SubTaskAgent:
        if agent_name not in _subagent_registry:
            raise ValueError(f"Unknown agent: {agent_name}")
        return _subagent_registry[agent_name]

    def _check_permission(agent_name: str, runtime: ToolRuntime[Any, AgentState]) -> None:
        """调用前兜底校验代理权限。

        校验放在工具函数内部，异常会被主 Agent 的 `ToolErrorHandlingMiddleware`
        转成错误消息返回给模型，模型可以据此改选其它代理。
        """

        if agent_permission is None:
            return
        if agent_permission.is_permitted(agent_name, runtime.context):
            return
        raise PermissionError(agent_permission.build_deny_message(agent_name))
    
    def task(
        agent_name: Annotated[str, "代理名称。必须是工具描述中的代理名称"],
        task_input: Annotated[str, "执行任务的内容，包含必要的上下文信息"],
        runtime: ToolRuntime[Any, AgentState]
    ) -> str | Command:
        """分发给指定的子代理执行任务"""

        logger.debug("Execute task subagent: %s, input: %s", agent_name, task_input)

        _check_permission(agent_name, runtime)
        agent = _get_subagent(agent_name)

        inputs = _prepare_state(
            content=task_input, runtime=runtime
        )

        result = agent.invoke(
            inputs,
            context=runtime.context
        )

        (message_text, state_update) = _return_message_with_state_update(result)

        # 仅当父 Agent 声明了该字段时才记录；该字段带 reducer，只写增量由框架合并
        if runtime.state.get(SUB_AGENT_CALLS_KEY) is not None:
            state_update[SUB_AGENT_CALLS_KEY] = [agent_name]
 
        return Command(update={
                **state_update,
                "messages": [
                    # 返回工具消息
                    ToolMessage(
                        name=tool_name,
                        content=message_text,
                        # 本次工具调用 ID
                        tool_call_id=runtime.tool_call_id
                    )
                ]
            }
        )
    
    async def atask(
        agent_name: Annotated[str, "代理名称。必须是工具描述中的代理名称"],
        task_input: Annotated[str, "执行任务的内容，包含必要的上下文信息"],
        runtime: ToolRuntime[Any, AgentState]
    ) -> str | Command:
        """分发给指定的子代理执行任务"""

        logger.debug("Execute task subagent: %s, input: %s", agent_name, task_input)

        _check_permission(agent_name, runtime)
        agent = _get_subagent(agent_name)

        inputs = _prepare_state(
            content=task_input, runtime=runtime
        )

        result = await agent.ainvoke(
            inputs,
            context=runtime.context
        )

        (message_text, state_update) = _return_message_with_state_update(result)

        # 仅当父 Agent 声明了该字段时才记录；该字段带 reducer，只写增量由框架合并
        if runtime.state.get(SUB_AGENT_CALLS_KEY) is not None:
            state_update[SUB_AGENT_CALLS_KEY] = [agent_name]
 
        return Command(update={
                **state_update,
                "messages": [
                    # 返回工具消息
                    ToolMessage(
                        name=tool_name,
                        content=message_text,
                        # 本次工具调用 ID
                        tool_call_id=runtime.tool_call_id
                    )
                ]
            }
        )
    
    for sub_agent in sub_agents:
        _register_subagent(sub_agent)

    logger.debug("Registry subagents: %s", _subagent_registry)

    tool_description = build_task_tool_description(sub_agents)

    return StructuredTool.from_function(
        name=tool_name,
        description=tool_description,
        func=task,
        coroutine=atask
    )


def _prepare_state(content: str, runtime: ToolRuntime[Any, AgentState]) -> dict:
    """准备 state"""
    # 创建一个新的状态字典，以避免修改原始数据
    state = {k: v for k, v in runtime.state.items() if k not in _EXCLUDED_STATE_KEYS}
    state["messages"] = [{"role": "user", "content": content}]
    return state


def _return_message_with_state_update(result: dict) -> tuple[str, dict]:
    if "messages" not in result:
        error_msg = (
            "SubTaskAgent must return a state containing a 'messages' key. "
            "in their state schema to communicate results back to the main agent."
        )
        raise ValueError(error_msg)

    state_update = {k: v for k, v in result.items() if k not in _EXCLUDED_STATE_KEYS}
    message_text = result["messages"][-1].text.rstrip() if result["messages"][-1].text else ""
    return (message_text, state_update)
