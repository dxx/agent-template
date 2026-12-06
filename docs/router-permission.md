# router 模式的 agent 权限

在 [router 模式](./router-agent.md) 下，控制路由可以调用**哪些任务代理**。

与工具权限互相独立：

- [工具权限](./tool-permission.md)：控制任务代理内部能用哪些工具
- 本文：**agent 权限**：控制路由能选哪些任务代理

## 与工具权限的本质差异

router 模式下，所有任务代理共用一个 `route` 工具：

```python
route(query: str, runtime: ToolRuntime) -> str
```

代理清单写在**路由提示词**里（`_ROUTER_PROMPT` 的 `{agents}`），而不是工具描述。另一个关键差异：代理名由**内部路由模型**决定，`route` 工具的参数里没有代理名——所以 `wrap_tool_call` 拿不到目标代理，兜底判断必须落在路由图内部。

| | 工具权限 | agent 权限（router） |
| --- | --- | --- |
| 「模型看不到」 | 从 `request.tools` 移除工具 | 按权限生成**路由提示词**里的代理清单 |
| 「调用前兜底」 | `wrap_tool_call` 校验工具名 | 过滤路由结果 + 调用代理前再判一次 |

## 权限模型

`src/agent/permission/agents.py`，router 体系一张独立的角色表（代理集合与 sub-agent 体系不同）：

```python
ROLE_ROUTER_AGENTS: dict[str, frozenset[str]] = {
    "guest": frozenset(),
    "reader": frozenset({"file_manager", "greeting", "review"}),
    "writer": frozenset({"file_manager", "greeting", "writing"}),
    "researcher": frozenset({"research", "greeting"}),
    "reviewer": frozenset({"review", "greeting"}),
}

def resolve_router_agents(role: str | Iterable[str] | None) -> frozenset[str]:
    ...
```

角色来自请求头 `user-role`，支持逗号分隔的多个角色，权限取并集。

## 权限如何传到 Agent

```text
请求头 user-role
    ↓
web/middleware/permission.py   →  resolve_router_agents(role)
    ↓
AppState.permission_agents
    ↓
AppAgentContext.permission_agents
    ↓
RouteAgentMiddleware 的 AgentPermissionPolicy 判定
```

`permission_agents` 为 `None` 表示不限制。

## AgentPermissionPolicy

与 sub-agent 模式共用同一个策略对象（`src/agent/middleware/prebuild/task_agent.py`），字段见 [sub-agent 模式的 agent 权限](./subagent-permission.md#agentpermissionpolicy)。

## RouteAgentMiddleware

`src/agent/middleware/prebuild/router_agent.py`，传入 `agent_permission` 即开启权限控制；不传则不做限制，常规体系行为不变。

```python
route_agent_middleware = RouteAgentMiddleware(
    graph_name="permission_router_graph",
    router_model=create_chat_model(enable_thinking=False),
    agents=agents,
    context_schema=AppAgentContext,
    # 代理权限：可见清单按权限过滤，调用前兜底校验
    agent_permission=AgentPermissionPolicy(),
)
```

### 1. 可见性：按请求生成路由提示词

路由提示词不再在初始化时静态生成，而是**每次请求**按当前权限渲染，只列出有权调用的代理：

```text
你是一个代理路由器，负责把用户请求拆分并分配给合适的代理执行。

可用代理:
- name: writing
  description: 写作代理
- name: greeting
  description: 问候代理
- name: file_manager
  description: 文件管理代理
```

无权代理不出现在清单里，路由模型不会选它们。

### 2. 兜底：过滤 + 调用前再判

即使路由模型（或用户显式指定）给出了无权代理，也会被拦下：

- `_filter_routers`：过滤路由模型的结果，去掉不存在和无权的代理
- `_build_target_routers`：过滤用户显式指定的代理（`context.agents`），避免绕过
- `_call_agent` / `_acall_agent`：调用代理前再判一次，无权则跳过该代理

```python
if not self._is_agent_permitted(agent_name, context):
    # 兜底：权限在路由阶段之后被收回时，跳过该代理
    logger.warning("Skip agent %s: no permission", agent_name)
    return {"results": []}
```

被跳过的代理不会执行，也不会向用户暴露权限差异——表现与「没有匹配到代理」一致。

## 权限版 router agent 体系

`src/agent/router/permission/`，与常规体系 `src/agent/router/` 并行存在、互不影响：

```text
src/agent/router/permission/
├── main.py          # create_permission_router_agent / get_permission_router_agent
├── writing.py       # PermissionWritingAgent
├── review.py        # PermissionReviewAgent
├── file_manager.py  # PermissionFileManagerAgent
├── user.py          # PermissionUserAgent
├── research.py      # PermissionResearchAgent
└── greeting.py      # PermissionGreetingAgent
```

组装：

```python
agents = [
    PermissionWritingAgent(),
    PermissionResearchAgent(),
    PermissionReviewAgent(),
    PermissionGreetingAgent(),
    PermissionFileManagerAgent(),
    PermissionUserAgent(),
]

route_agent_middleware = RouteAgentMiddleware(
    graph_name="permission_router_graph",
    router_model=create_chat_model(enable_thinking=False),
    agents=agents,
    context_schema=AppAgentContext,
    agent_permission=AgentPermissionPolicy(),
)

create_agent(
    name="permission_router_agent",
    model=create_chat_model(enable_thinking=False),
    context_schema=AppAgentContext,
    middleware=[
        route_agent_middleware,
        SystemTimeMiddleware(),
        SummarizationMiddleware(...),
        ToolCallsPatchMiddleware(),
        ToolErrorHandlingMiddleware(),
        message_record_middleware,
    ],
)
```

每个任务代理内部再挂 [工具权限](./tool-permission.md)：

```python
middleware=[
    MCPClientMiddleware(...),
    # 工具权限过滤。必须放在最后，才能看到动态注入的工具
    ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any](),
]
```

## 接口

| 路径 | 说明 |
| --- | --- |
| `POST /router/permission/chat/stream` | 带权限的 router 对话 |

请求头：

```text
user-token: user_123
user-role: writer
chat-id: chat_xxx
```

请求体支持 `agents` 字段显式指定代理（跳过路由模型的路由判断），指定的代理同样要过权限判定：

```json
{
  "content": "查一下最新的论文",
  "agents": [
    {"name": "research", "query": "搜索关于 Agent 的论文"}
  ]
}
```

测试用例见 `tests/router_permission_chat_api.http`。

## 注意

- **主 Agent 是否调用 `route` 由模型决定**：请求体里的 `agents` 只进 `context.agents`，主 Agent 的模型看不到；模型判断不需要路由时会直接回答，不会产生 `route` 调用。
- **线程历史共享**：`thread_id` 由 `user_id + chat_id` 哈希得到，不同接口共用同一 chat-id 会共享会话历史。
- **路由提示词按请求生成**，因此权限在会话中途变化时，下一轮就会生效。
