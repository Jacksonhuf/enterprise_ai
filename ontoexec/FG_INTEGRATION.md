# F/G—D/E 接入入口（实现中）

使用 `app.fg_api:app`，不要使用 `run.py` 或 `app.api:app`：原入口会注册 Mock 路由。

```sh
cd ontoexec
export DE_FG_URL=http://127.0.0.1:8080
export DE_DATA_DIR=/path/to/dedicated-fg-de-data
# 从部署秘密环境注入与 F/G 相同的 COGNARA_SERVICE_TOKEN
python -m uvicorn app.fg_api:app --host 127.0.0.1 --port 8033 --workers 1
```

F/G 使用现有 `--cognitive-url http://127.0.0.1:8033` 参数；该参数会禁止启动 mockae。
F/G 当前宿主仍须 `--demo`，代表本地验证身份，不代表 D/E 使用模拟业务执行。

已实现服务发现、直接规则执行、E 服务调用三条 internal 路由。
每个请求通过 F/G identity/introspect 校验委托，以 authorization/check 实时授权。
调用方提交的 principal 不作为身份依据。D 缓存读取前重新鉴权，直接执行的幂等键绑定企业、用户、应用、发布和轮次，输入变化返回冲突。

本轮仅允许显式输入的 `rule.moq.min_batch`、`rule.capacity.overload`、`rule.atp.can_commit`。
调用实际 D1/D2/D3 和 E 编排，不启动 C2，不导入 A/B/C 数据或 mock roles。
资产元数据 assets.json、E 服务定义与发布、F/G 同名资源授权需要显式准备；入口不自动授予权限或创建合成业务数据。
服务 ID/版本原样使用，不把 replenishment-gap 冒充为 OntoExec 的其他服务。

尚未完成：前端完整目录/引用发布检查协议、执行上下文收据、证据读取、服务调用原子幂等、G2 审计回传、真实 F/G 进程端到端验证。
本入口不是全量替代 A—E 网关，不支持的路径返回 404，不回退 Mock。
E 调用当前不承诺跨重启幂等；不得自动重试不确定的服务调用。
平台本地审计仍保留，不等同于已接通 G2。

验证：`python tests/test_fg_boundary.py`。这是边界单元测试，不能当作真实 F/G 联调通过证据。
