# 本地企业业务 MCP 共享试用：创建与发布

仅限 F/G 回环演示实例 `127.0.0.1:8080`，租户 `42`、数据范围 `east`。操作需串行。脚本不签发委托、不启动服务，也不修改 A/B/C 或 D/E 策略。

从企业平台仓库根目录执行：

```powershell
python -X utf8 business-mcp/tools/prepare_shared_demo_app.py
python -X utf8 business-mcp/tools/publish_shared_demo_app.py
```

准备脚本仅创建或复用唯一的同名空白草稿；发布完成后不用再运行准备脚本。发布脚本无参数时只读。它要求生成的共享应用 `app_9fdb954ba1f799914d0ec004`、已审查的试点发布以及模型 `local-agent-449`，不改动原试点。

仅在操作员确认**新的共享应用 ID** 已通过 A4/C2/C1 和 D/E 授权验证后，才执行：

```powershell
python -X utf8 business-mcp/tools/publish_shared_demo_app.py --apply --temporary-demo-user-publisher
```

`demo-engineer` 保存草稿。由于图夹具只允许 `demo-user` 的 A4 配置读取，`demo-admin` 仅给 `demo-user` 一条该应用的临时 `application.publish`，用于通过同一草稿版本的 F/G 发布检查并发布；随后立即撤销该条授予，失败时也执行撤销。F/G 一旦存在显式管理授予历史，即使已撤销，也不会回退到演示构建角色；因此给 `demo-engineer` 保留此应用的 `application.edit` 以读取快照（F/G 没有单独的快照读取授权）。业务委托的用户仍为 `demo-user`，两种身份不互换。

`demo-admin` 给共享应用授予两个指定资产的 `asset.context.read` 和 `execution.invoke`，以及 `replenishment-gap` 的 `service.invoke`；发布快照只引用 `v1.1`。发布后才给 `demo-user` 授予 `application.use`。脚本核对其可见性，并确认该用户仍无管理权限。

保存脚本输出的发布与授予 ID。运行中止时，先按错误确认已发生的步骤；同一已审查配置可重试。需要撤回用户访问时，由治理操作员仅撤销本次 `application.use` 的授予 ID；如需彻底停用，由各边界操作员分别撤销该共享应用的应用侧授权和上游绑定，保留审计与原试点。发布检查仅验证模型和引用，不能替代 MCP 运行时正反例测试。
