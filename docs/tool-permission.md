# 工具权限

按当前请求用户的角色，控制 Agent 可以使用哪些工具。

权限只作用于**带权限的接口**（`/permission/chat/stream`、`/router/permission/chat/stream`），常规接口不受影响。

## 权限模型

权限分两层定义，都放在 `src/agent/permission/tools.py`：

- **角色 → 权限标识**：`ROLE_PERMISSIONS` 声明角色拥有哪些权限
- **权限标识 → 工具名**：`PERMISSION_TOOLS` 声明某个权限对应哪些工具

```python
PERMISSION_TOOLS: dict[str, frozenset[str]] = {
    "fs:read": frozenset({"ls", "read_file"}),
    "fs:write": frozenset({"write_file", "edit_file"}),
    "user:read": frozenset({"get_user_info"}),
    "user:write": frozenset({"save_user_info"}),
    # MCP 工具名带 server 前缀（langchain_mcp_adapters 拼成 f"{server}_{tool}"），
    # 这里用 `*` 通配符表示前缀匹配，如 `arxiv_*` 匹配 `arxiv_search`。
    "mcp:arxiv": frozenset({"arxiv_*"}),
}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "guest": frozenset(),
    "reader": frozenset({"fs:read", "user:read"}),
    "writer": frozenset({"fs:read", "fs:write", "user:read", "user:write"}),
    "researcher": frozenset({"mcp:arxiv"}),
}
```

`resolve_permission_tools(role)` 把角色解析成最终的**工具名集合**：

```python
from agent.permission.tools import resolve_permission_tools

resolve_permission_tools("writer")
# frozenset({'ls', 'read_file', 'write_file', 'edit_file',
#             'get_user_info', 'save_user_info'})
```

匹配规则：

| 写法 | 含义 |
| --- | --- |
| `read_file` | 精确匹配工具名 |
| `arxiv_*` | 前缀匹配，命中 `arxiv_search`、`arxiv_get_paper` 等 |

## 角色来源

角色来自请求头 `user-role`，支持**逗号分隔的多个角色**，各角色权限取**并集**：

```text
user-role: reader,writer
```

角色名大小写敏感，未知角色按无权限处理（最小权限原则）。角色解析在 `src/agent/permission/roles.py`：

```python
from agent.permission.roles import parse_roles

parse_roles("reader,writer")   # ('reader', 'writer')
parse_roles(None)              # ()
```

> 示例用途：生产环境应从可信的签名 token 里解析角色与权限，不能采信客户端自带的角色标识。

## 权限如何传到 Agent

权限随请求上下文传递，不使用全局变量——主 Agent 是全局单例，用全局变量会并发串号。

```text
请求头 user-role
    ↓
web/middleware/permission.py  →  解析成工具名集合
    ↓
AppState.permission_tools     （web 层，请求级）
    ↓
AppAgentContext.permission_tools   （agent 层，运行上下文）
    ↓
ToolPermissionMiddleware 按上下文判定
```

`permission_tools` 为 `None` 表示**不限制**（不挂权限中间件、或上下文未带该字段）。

`web/middleware/permission.py` 只对带权限的路径生效：

```python
_PERMISSION_PATHS = {
    "/permission/chat/stream": resolve_permission_agents,
    "/router/permission/chat/stream": resolve_router_agents,
}
```

## ToolPermissionMiddleware

`src/agent/middleware/prebuild/tool_permission.py`，分两层配合：

### 1. 可见性（`wrap_model_call`）

把无权使用的工具从**模型可见的工具列表**里移除。模型看不见 → 通常不会调用。

### 2. 强制点（`wrap_tool_call`）

执行前再校验一次，防止模型凭历史消息或幻觉调用无权工具。

```python
from agent.middleware import ToolPermissionMiddleware

permission_mw = ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any]()
```

| 参数 | 说明 |
| --- | --- |
| `predicate` | 权限谓词 `(tool_name, context) -> bool`。默认 `is_tool_permitted`（读上下文的 `permission_tools`）。权限体系不同时传自定义谓词即可，无需改中间件 |
| `allowed_tools` | 不受权限控制的工具名，直接放行，优先于 `predicate` |
| `deny_message` | 拒绝时的错误信息模板，支持 `{name}` 占位符。默认 `"Error: {name} is not a valid tool."` |

默认拒绝措辞刻意与 langgraph 的「工具不存在」提示保持一致，模型会认为没有这个工具，而不会转述成「你没有权限」，从而不向用户泄露权限差异。

### 中间件顺序

`ToolPermissionMiddleware` 必须放在 middleware 列表**最后**（最内层），否则看不到 `SkillsMiddleware` / `MCPClientMiddleware` 运行时动态注入的工具：

```python
middleware=[
    SkillsMiddleware(...),
    MCPClientMiddleware(...),
    ToolPermissionMiddleware(...),   # 最后
]
```

### 放行名单

有些工具是基础设施，不该受权限约束（如技能系统的 `load_skill`、`read_source_file`）：

```python
ToolPermissionMiddleware(
    allowed_tools=["load_skill", "read_source_file", "greet"],
)
```

## 与人工审批共存

若某工具同时配置了 HITL 审批，模型可能凭历史消息重新调用它，从而**先触发 HITL 中断**——出现「无权限却弹审批」。

解决：HITL 的 `interrupt_on` 复用**同一个中间件实例**的 `is_permitted` 作为 `when` 谓词。无权限的调用会跳过审批，直接落到强制点被拒绝。

```python
permission_mw = ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any]()

def _when_permitted(request: ToolCallRequest) -> bool:
    return permission_mw.is_permitted(
        request.tool_call.get("name", ""),
        request.runtime.context,
    )

HumanInTheLoopMiddleware(
    interrupt_on={
        "write_file": {
            "allowed_decisions": default_allowed_decisions,
            "description": default_markdown_description_callable,
            "when": _when_permitted,
        },
    }
)
```

复用实例可保证审批判断与强制点使用完全一致的规则（含 `allowed_tools`）。反过来，若两处各写一套判定，就会出现「HITL 放行但被强制点拒绝」的分叉。

## 使用示例

给子代理挂上工具权限：

```python
agent = create_agent(
    model=create_chat_model(enable_thinking=False),
    name=SubAgentEnum.FILE_MANAGER.value,
    system_prompt=AGENT_PROMPT_FILE_MANAGER,
    context_schema=AppAgentContext,
    tools=[read_file, write_file],
    middleware=[
        HumanInTheLoopMiddleware[...](...),
        # 工具权限过滤。必须放在最后
        ToolPermissionMiddleware[AgentState[Any], AppAgentContext, Any](),
    ],
)
```

带权限的 agent 体系见：

- [sub-agent 模式的 agent 权限](./subagent-permission.md)
- [router 模式的 agent 权限](./router-permission.md)
