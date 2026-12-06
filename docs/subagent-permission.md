# sub-agent 模式的 agent 权限

在 [sub-agent 模式](./subagents.md) 下，控制主 Agent 可以调度**哪些子代理**。

与工具权限互相独立：

- [工具权限](./tool-permission.md)：控制子代理内部能用哪些工具
- 本文：**agent 权限**：控制主 Agent 能调度哪些子代理

## 与工具权限的本质差异

子代理**不是**独立的 tool。所有子代理共用一个 `task` 工具，代理名是工具参数：

```python
task(agent_name: str, task_input: str, runtime: ToolRuntime) -> Command
```

代理清单写在 `task` 工具的**描述**里。因此 agent 权限的两层控制点是：

| | 工具权限 | agent 权限 |
| --- | --- | --- |
| 「模型看不到」 | 从 `request.tools` 移除工具 | **改写 `task` 工具描述**里的代理清单 |
| 「调用前兜底」 | `wrap_tool_call` 校验工具名 | `task` 工具函数内部校验 `agent_name` |

## 权限模型

`src/agent/permission/agents.py`，sub-agent 体系一张角色表：

```python
ROLE_AGENTS: dict[str, frozenset[str]] = {
    "guest": frozenset(),
    "reader": frozenset({"file_manager", "greeting"}),
    "writer": frozenset({"file_manager", "greeting", "user"}),
    "researcher": frozenset({"research", "greeting"}),
}

def resolve_permission_agents(role: str | Iterable[str] | None) -> frozenset[str]:
    ...
```

角色来自请求头 `user-role`，支持逗号分隔的多个角色，权限取并集。

## 权限如何传到 Agent

```text
请求头 user-role
    ↓
web/middleware/permission.py   →  resolve_permission_agents(role)
    ↓
AppState.permission_agents
    ↓
AppAgentContext.permission_agents
    ↓
SubAgentMiddleware 的 AgentPermissionPolicy 判定
```

`permission_agents` 为 `None` 表示不限制。

## AgentPermissionPolicy

`src/agent/middleware/prebuild/task_agent.py`。由调度方（`SubAgentMiddleware` / `RouteAgentMiddleware`）持有，**可见性过滤与执行前兜底共用同一个 `is_permitted`**，避免两处判定分叉。

```python
@dataclass(frozen=True)
class AgentPermissionPolicy:
    predicate: AgentPredicate | None = None
    allowed_agents: frozenset[str] = frozenset()
    deny_message: str | None = None
```

| 字段 | 说明 |
| --- | --- |
| `predicate` | 权限谓词 `(agent_name, context) -> bool`。默认 `is_agent_permitted`（读上下文的 `permission_agents`） |
| `allowed_agents` | 无条件放行的代理名 |
| `deny_message` | 拒绝时的错误信息模板，支持 `{name}` 占位符。默认 `"Error: unknown agent: {name}"` |

默认拒绝措辞伪装成「代理不存在」，不向用户暴露权限差异。

## SubAgentMiddleware

`src/agent/middleware/prebuild/subagents.py`，传入 `agent_permission` 即开启权限控制；不传（`None`）则完全不做限制，常规体系行为不变。

```python
permission_mw = AgentPermissionPolicy()

SubAgentMiddleware(
    sub_agents=sub_agents,
    agent_permission=permission_mw,
)
```

### 1. 可见性：改写 `task` 工具描述

按权限过滤子代理清单，再重建 `task` 工具描述：

```text
运行一个子代理来执行任务

可用的代理:
- file_manager: 文件管理代理
- greeting: 问候代理
```

无权代理不出现在清单里，模型自然不会选它。

**一个都无权时**，直接移除 `task` 工具本身——模型连调度入口都看不到。

### 2. 兜底：调用前校验

模型仍可能凭历史消息或幻觉调用无权代理，因此 `task` 工具函数内部再校验一次，无权则抛 `PermissionError`：

```python
def _check_permission(agent_name, runtime) -> None:
    if agent_permission is None:
        return
    if agent_permission.is_permitted(agent_name, runtime.context):
        return
    raise PermissionError(agent_permission.build_deny_message(agent_name))
```

**为什么放在工具函数内部**：中间件的 `wrap_*` 钩子是嵌套的（列表靠前的包住靠后的）。`ToolErrorHandlingMiddleware` 捕获工具执行期间抛出的异常，转成模型可见的错误 ToolMessage：

```text
工具调用失败: PermissionError: Error: unknown agent: research
```

模型据此改选其它代理。若把校验放在更外层的中间件里，异常会绕过 `ToolErrorHandlingMiddleware` 直接中断整个请求。

## 权限版 agent 体系

`src/agent/subagents/permission/`，与常规体系 `src/agent/subagents/` 并行存在、互不影响：

```text
src/agent/subagents/permission/
├── main.py          # create_permission_main_agent / get_permission_main_agent
├── file_manager.py  # PermissionFileManagerAgent
├── user.py          # PermissionUserAgent
├── research.py      # PermissionResearchAgent
└── greeting.py      # PermissionGreetingAgent
```

主 Agent 的组装：

```python
sub_agents = [
    PermissionFileManagerAgent(),
    PermissionUserAgent(),
    PermissionResearchAgent(),
    PermissionGreetingAgent(),
]

create_agent(
    name="permission_main_agent",
    system_prompt=AGENT_PROMPT_MAIN,
    model=create_chat_model(enable_thinking=False),
    context_schema=AppAgentContext,
    state_schema=AppAgentState,
    middleware=[
        SubAgentMiddleware(
            sub_agents=sub_agents,
            # 代理权限：可见清单按权限过滤，调用前兜底校验
            agent_permission=AgentPermissionPolicy(),
        ),
        SystemTimeMiddleware(),
        SummarizationMiddleware(...),
        ToolCallsPatchMiddleware(),
        ToolErrorHandlingMiddleware(),
        message_record_middleware,
    ],
)
```

每个子代理内部再挂 [工具权限](./tool-permission.md)：

```python
middleware=[
    # 工具权限过滤。必须放在最后
    ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any](),
]
```

## 接口

| 路径 | 说明 |
| --- | --- |
| `POST /permission/chat/stream` | 带权限的 sub-agent 对话 |

请求头：

```text
user-token: user_123
user-role: writer
chat-id: chat_xxx
```

测试用例见 `tests/permission_chat_api.http`。

## 注意

- **线程历史共享**：`thread_id` 由 `user_id + chat_id` 哈希得到，不同接口共用同一 chat-id 会共享会话历史。
- **主 Agent 是全局单例**，权限必须随上下文传递，不能用全局变量。
