# ISSUE-003 · A/B/C 服务默认只有 /health 可用，缺少可被 D/E 调用的装配入口

## 当前状态（2026-12-01）

**已修复组件装配缺口。** 仓库现提供：

- `build_abc_providers(...) -> AbcProviders`：由可信宿主注入数据库连接、
  identity、policy、scope、Ontop readiness 等依赖，不在服务内部打开或猜测配置；
- `compose_api(providers, TrustedHttpRuntime(...))`：一次挂载 A4、A1/B1、
  可选 ABC-VAL，并绑定 Host 提供的逐请求 A4 evidence 与 Bearer 验证器；
- `compose_route_inventory()`：启动时输出不含秘密的模块路由自检。

默认 `cognitive_platform.main:app` 仍保持 fail-closed，避免空配置自动连库或开启
验证工作台。采用建议方案 A，并额外提供一个正式 HTTP composition 门面。

验证：

```text
python -m pytest -q \
  modules/ontologymodel/backend/tests/contract/test_abc_composition.py

3 passed
```

证据见
[test-report-issue-240-abc-composition-20261201.md](../development/test-report-issue-240-abc-composition-20261201.md)。

| 项 | 内容 |
|---|---|
| 收件人 | **A/B/C 责任人**（涉及 BE-09 A4、BE-10 C2、BE-02 G1、ABC-VAL） |
| 提出方 | D/E 联调测试组（扮演 F/G） |
| 日期 | 2026-11-29 |
| 类型 | 接口 / 装配缺失 |
| 严重度 | 高（阻塞 D/E ↔ A/B/C 联调） |

## 1. 背景

按目标架构，**对外只有一套服务（D/E）**，A/B/C 是它的下游能力，由 D/E 通过**进程内 function call** 调用（不是 HTTP 微服务）。

但当前代码里，D/E 拿不到一个"可调用的 A/B/C 装配体"，A/B/C 自己的 HTTP 面也默认关闭。两边都卡住。

## 2. 实测：服务起来后只有 /health 可用

按 README 8.4 启动：

```bash
python -m uvicorn cognitive_platform.main:app --app-dir backend/src --host 127.0.0.1 --port 8000
```

实测（Ubuntu 24.04 / Python 3.12 / MySQL 8.0.46 / 数据已导入）：

| 请求 | 返回 |
|---|---|
| `GET /health` | **200** `{"status":"ok"}` |
| `GET /api/a4/assets?limit=3` | **503** `{"error":{"code":"UNAVAILABLE"}}` |
| `GET /api/abc-val/status` | **503** `{"error":{"code":"NOT_READY","reason":"WORKBENCH_DISABLED"}}` |

## 3. 原因（代码位置）

### 3.1 A4：可信请求依赖默认返回 None

`backend/src/cognitive_platform/domains/a_assets/a4_rest.py`

```python
def a4_request() -> A4Request | None:
    """Overridable by trusted application composition; never parses requester identity."""
    return None                     # ← 默认 None
TrustedRequest = Annotated[A4Request | None, Depends(a4_request)]
```

所以每个 A4 端点第一行就是 `if trusted is None: return _error("UNAVAILABLE")`。

### 3.2 ABC-VAL：需要显式安装到 app.state

`backend/src/cognitive_platform/abc_val_rest.py`

```python
state = getattr(request.app.state, "abc_val", None)
if not isinstance(state, LocalWorkbench):
    raise WorkbenchError("NOT_READY", reason="WORKBENCH_DISABLED")
```

### 3.3 装配只出现在测试里，main.py 没有

```
backend/tests/contract/test_be09_a4_contract.py:356
    app.dependency_overrides[a4_request] = lambda: A4Request(...)
backend/tests/contract/test_abc_val_workbench.py:37
    monkeypatch.setattr(app.state, "abc_val", LocalWorkbench(...))
```

`main.py` 只有：

```python
app.include_router(health_router)
app.include_router(a4_router)
app.include_router(abc_val_router)
```

**没有任何 composition 代码**。也就是说：这三个 router 挂上去了，但依赖从来没被满足。

## 4. 影响

| 想做的事 | 现在 | 原因 |
|---|---|---|
| D/E 通过 C2 查业务数据 | ❌ | C2Service 需要 repository + ontop + access + identities，没有工厂函数 |
| D/E 通过 A4 取资产上下文 | ❌ | a4_request 未装配 |
| 跑 A/B/C 的验证工作台 | ❌ | 需要 app.state.abc_val |
| 证明 A/B/C 能读真实 MySQL 数据 | ⚠️ 只能写临时脚本直连 service | 没有正式入口 |

## 5. 我们需要什么（三选一）

| 方案 | 交付物 | 说明 |
|---|---|---|
| **A（首选）** | 一个 `bootstrap.py` / 工厂函数，例如<br>`build_components(env) -> Components{a4, c2, b1, a5, access, ...}` | D/E 在进程内 import 后直接用；HTTP 只作可选门面 |
| **B** | 一个可启动的 composition 入口，例如<br>`cognitive_platform.composed:app` | 里面完成 `dependency_overrides` 与 `app.state.abc_val` 装配 |
| **C** | 文档 + 示例片段，说明"外部调用方应如何装配" | 我们照文档自己写 harness（但这段代码就落到了调用方，等于接口定义在口头） |

**我们倾向 A**：因为目标架构是"一套服务、进程内 function call"，最需要的就是一个**稳定的组件工厂**，而不是 HTTP。

## 6. 我们这边的临时做法（不修改你们任何文件）

为了不空等，我们准备写一个**测试夹具**（放在我们自己的目录，不进你们仓库）：

- import 你们的 `A4Service` / `C2Service` / `AccessControl`
- 用 `dependency_overrides` 把 A4 打开
- 用我们自己的 C2→D/E 端口适配器做桥接
- 在 8033/8034 起一个**仅供联调**的进程

这份夹具我们会标注为"临时、非产品代码"。**它不能替代你们提供正式入口。**

## 7. 请确认

1. 采用 A / B / C 哪个方案？
2. 若选 A，能否给出 `Components` 的最小字段清单（D/E 需要：资产查询、语义查询、判权、定义读取）？
3. C2 的 `QueryRequest` 与 D/E 的 `query_ir` 如何映射，由谁负责转换？
