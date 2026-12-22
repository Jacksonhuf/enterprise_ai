# 本地业务 MCP：给其他 Harness 挂载

本入口复用本地已经发布和授权的 A4、C2、C1 与 D/E。其他 Harness 通过 stdio 列举和调用工具，由它自己的模型组织最终回答。当前验证环境：Windows + WSL Ubuntu-24.04；A4/C2/C1 `18082`、D/E `8034`，本地 F/G `8080` 用于查授权应用的当前发布，不走对话接口。代理只监听 WSL 回环 `18770`。

## 启动代理

由本机联调操作员从受信的独立 `business-mcp` 目录启动。从旧入口迁移时，须更新 WSL 工作目录和 Python 模块名，再切换客户端。请勿将操作员命令配置为 Harness 的启动命令。

在启动之前，由现有受信的本地签发流程在包外生成以下 JSON。文件必须位于仅操作员可写的目录（如 `/run` 下操作员专用目录），为 `root` 所有、权限 `0600` 的普通文件，不使用符号链接，不提交 Git。下例只展示字段，不能直接使用：

```json
{
  "application_id": "<授权 F/G 应用 ID>",
  "application_token": "<读取 F/G 应用发布快照的用户 Bearer 凭据>",
  "tenant_id": "<租户字符串>",
  "user_id": "<实际用户 ID>",
  "release_id": "<当前发布 ID>",
  "turn_id": "<为本次授权分配的唯一 turn ID>",
  "expires_at": 0,
  "service_token": "<专用上游服务凭据>",
  "delegations": {
    "application_turn": "<经授权签发的委托>",
    "application_configuration": "<经授权签发的委托>",
    "evidence_read": "<经授权签发的委托>"
  },
  "query_manifest": {
    "config": {"key": {"asset_id": "<资产 ID>", "mapping_id": "<Mapping ID>"}, "revision": 1, "digest": "<配置摘要>"},
    "scope": {"tenant_id": "<租户字符串>", "users": ["<租户>/<用户>"], "applications": ["<租户>/<应用>"], "queries": []}
  }
}
```

`expires_at` 为 UTC Unix 秒（整数），到期时间不晚于最早到期的委托，并且从启动时起不超过一小时。各用途委托须绑定同一经授权的用户＋应用、发布版本、turn 和各自的 purpose。`query_manifest` 填入由操作员核准的 C2 配置和数据范围；使用原有本机 manifest 时，在包外将其 JSON 对象放入该字段。`scope.queries` 使用实际已授权 selector（`object_item`、可选 `field_item`、`operation`、`subjects` 等），不应按自然语言猜测。启动器仅通过 F/G HTTP 核对当前发布、限制引用的服务和资产，并生成独立的短期客户端凭据；不会导入签发器或读上游内部路径。

```powershell
$repo = '/mnt/d/XXY/AI大模型/TOB多智能体/代码相关/enterprise_ai/business-mcp'
$grant = '/run/business-mcp-operator/grant.json'
wsl.exe -d Ubuntu-24.04 -u root -e systemctl stop cognara-business-mcp-demo.service
wsl.exe -d Ubuntu-24.04 -u root --cd $repo -e systemd-run --unit=cognara-business-mcp-demo --collect --working-directory=$repo /opt/abc/venv/bin/python -m business_mcp.mcp_local_demo --grant-file $grant --client-user xxy_s
wsl.exe -d Ubuntu-24.04 -u root -e systemctl is-active cognara-business-mcp-demo.service
wsl.exe -d Ubuntu-24.04 -u xxy_s -e test -r /run/cognara-business-mcp/client-1000
```

如果是首次启动，停止尚不存在的 unit 可能报错，可以直接执行启动命令。客户端配置仅引用短期代理凭据文件。该凭据随代理授权在一小时后到期；无需向 Harness 注入平台签名密钥或共享服务凭据。只在这台本地联调机器使用，不配置端口转发。

## Harness 配置

这是固定入口，日常版本升级不改下列配置。版本兼容及客户端工具刷新边界见[固定接入契约](public-contract.md)。

```json
{
  "mcpServers": {
    "enterprise-business": {
      "command": "wsl.exe",
      "args": [
        "-d", "Ubuntu-24.04", "-u", "xxy_s", "--cd",
        "/mnt/d/XXY/AI大模型/TOB多智能体/代码相关/enterprise_ai/business-mcp",
        "-e", "env", "COGNARA_MCP_CLIENT_TOKEN_FILE=/run/cognara-business-mcp/client-1000",
        "/opt/abc/venv/bin/python", "-m", "business_mcp.mcp_server"
      ]
    }
  }
}
```

如果配置界面只提供 stdio 的 command 和 args，直接填入上面的对应值。原有九个工具保持不变；当前本地演示代理还授权 `submit_service_execution` 和 `get_service_execution_status`。支持结构化输出的协议版本会返回 `structuredContent`。

查询图关系前先调用 `describe_graph_queries`。已知资产 ID 时可显式传入；本地演示也可传 `{}`，代理仅检查本次发布引用的资产（最多 8 个），用与查询相同的 `application_turn` 委托请求 C1 的 `/c1/v1/graph-capabilities`。按返回的 `business_key` 找到 `start`，选择允许的方向与深度；查关系时优先选择 `has_neighbors: true` 的方向，再把原样的 `asset_id`、`start`、`predicate` 和所选 `direction`、`depth` 传给 `query_graph_facts`。能力发现不读取图库，查询仍会重新检查实时授权及结果限制。启用时需更新现有受信 ABC 的代码并重新加载该进程，再用有效操作员授权重新启动代理，最后重新连接 MCP stdio 客户端以刷新工具列表。不需要重装 Neo4j 或重发应用。

这里的实时授权是 C1 的授权（含委托有效期和精确的图范围）；本地演示代理在启动时核对 F/G 发布快照及资产引用，不实时同步 F/G 的撤权。停用本地演示时，不能只依赖变更 F/G，应同时停用代理或撤回其本地 C1 授权。

本地共享演示应用使用独立的 C2 查询范围；原验收应用仍保留原范围。表中订单是联调样本，不是 MCP 内置路由。试用者可查询该应用范围内已映射的订单、客户、成品、库存和 BOM。共享发布 `release_798477c228ea1908e65e8e06` 选择 `replenishment-gap@v1.2`；四张授权订单均已实测。旧发布仍可保留 `v1.1` 的单例契约。Neo4j 读取的是已授权的 BL-02 替代料样本，不代表整个关系数据库都已投影到图库。

### 长服务调用：先提交，再查询状态

1. 调用 `list_business_capabilities` 确认发布版本和输入，再调用 `submit_service_execution`，传入 `service_id`、`version`、`arguments` 及调用方生成的不含敏感信息的 `request_key`（如 UUID）。同一意图使用同一个 key；不要同时调用 `invoke_business_service` 执行同一个意图。
2. 保存返回的 `execution_handle`，每隔 2–5 秒调用 `get_service_execution_status`，参数为 `{"execution_handle":"<返回的句柄>"}`。`QUEUED`、`RUNNING` 表示仍在等待，查询只读取代理内存，不会再次执行。`SUCCEEDED` 的 `execution` 与同步工具结果结构相同；仍需检查其中的业务 `status`（包括 `PARTIAL`、`EMPTY`），并用其中的 `execution_ids` 调用 `get_execution_trace` 获取证据。`FAILED` 和 `UNKNOWN` 附带结构化 `error`。
3. 在同一代理进程、同一有效授权内，用相同 key 和输入提交返回同一个句柄；同 key 不同输入返回 `REQUEST_KEY_CONFLICT`。每份授权只有一个异步执行 worker，最多 8 个排队/运行、合计最多保留 32 个已接纳任务（包括已完成）。超出返回 `JOB_LIMIT`，该次新任务未被接纳。授权到期后拒绝新提交和查询，未开始的排队任务不再派发。单个同步请求不会独占代理，但同一 stdio 连接中的前一个同步调用仍需先结束。

队列、结果和去重记录只在该代理进程内存中，没有持久化或跨进程续接。代理重启、授权过期、`JOB_UNKNOWN` 或无法确认提交/执行结果时，**不代表未执行，不得自动重试或换 key 重提**。请先由操作员核对已有执行记录和证据；仍在同一有效进程且已有句柄时，可以继续查询状态。此入口不改变 D/E 的调用和授权契约。

启用：先在 `business-mcp` 目录运行 `python -m pytest -q`。操作员在获准后按本页“启动代理”用有效授权重新启动同一个本地 unit，再重新连接原 stdio 客户端并确认 `tools/list` 列出两个新工具；不变更客户端配置、不需重启 D/E。直接使用自定义代理配置的部署，可在现有 `tools` 列表中明确加入两个新工具（共用原 `application_turn` 委托和 release/turn 绑定），不加入则不授予。真实验收时，用一笔经批准的测算走提交→状态→证据链；确认重复提交同 key 返回同句柄，不用同步工具重做这一笔。

## 验收用例

关系查询的 `subject` 是单个可选的主体 IRI，不是数组。`LIST` 带 `field_item` 且不传 `subject`，会读取该字段在**当前授权主体范围内的一页**；只有 `has_more=false` 才表示没有下一页。需要其余数据时用 `limit` 和 `offset` 继续读取，按主体 IRI 关联不同字段的结果。`COUNT` 统计的是它自己的授权查询范围，不能据此推断整库记录数，也不能代替某个字段的分页检查。

| 自然语言提问 | 已验证的工具结果 |
|---|---|
| 批量查客户订单数量 | 共享试用范围内 C2 返回 SO1001=180、SO1002=200、SO1003=120、SO1004=90；源记录没有单位；越界主体仍被拒绝 |
| 查 BL-02 有哪些替代料，各是什么状态 | 真实 Neo4j 返回两条关系，ALT-01 已批准、ALT-02 已驳回 |
| 测算 SO1002 目标 350 的补货缺口，并给出执行依据 | 四行物料缺口，可按同一执行编号取回结构化证据；验收执行 `exe_67d3b8b7c41d4536821aa4e0451d3d18` |

也验证了代理拒绝无凭据请求，非 root 客户端可以完成 stdio 握手、工具发现和真实资产查询。上述验收针对协议和业务链路；目标 Harness 的模型选工具效果由挂载后验证。

### 共享应用回归（2026-12-20）

- LIST 分两页各 2 条，`has_more` 依次为 `true` 和 `false`。非法参数返回 `INVALID_ARGUMENTS`；越界主体返回 `SCOPE_DENIED`，不据此确认主体是否存在。错误带 `code`、`retryable` 和 `unknown_outcome`，支持结构化和旧客户端文本回退。
- `describe_graph_queries` 不要求使用者已知 IRI；先取当前授权范围内的可执行条件，再读真实 Neo4j。BL-02 返回 2 条关系，越界起点被拒绝。
- 在同一 stdio 配置下，以目标 300 测算 SO1001、SO1002、SO1003、SO1004，四笔结果与独立 SQL 实际源数据对账一致，证据均可按执行编号回查。执行编号依次为 `exe_668926a73ee54ab69766ca7b6c910697`、`exe_e06e9ab3ac2f4d46b1f0e991aeff0c52`、`exe_88a0013a28984189850bb384586afc6a`、`exe_31b157d650a64825919912d27c3d220d`。
- 这些是同一库存快照下的独立假设测算，不是四张订单同时抢占或分配库存，也不是交期承诺。当前不跨工厂汇总或在多个 BOM 版本间猜选；C2 必须提供所选成品的完整授权 BOM。
- 复跑：从 `business-mcp` 目录运行 `PYTHONPATH=. python tools/smoke_shared_demo.py --token-file <本地客户端凭据路径> --asset-id <授权订单资产ID>`；加 `--run-services` 会执行四笔测算。
