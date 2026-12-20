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

如果配置界面只提供 stdio 的 command 和 args，直接填入上面的对应值。工具共八个：`discover_business_assets`、`get_asset_context`、`describe_relational_queries`、`query_relational_facts`、`query_graph_facts`、`list_business_capabilities`、`invoke_business_service`、`get_execution_trace`。支持结构化输出的协议版本会返回 `structuredContent`。

## 验收用例

| 自然语言提问 | 已验证的工具结果 |
|---|---|
| 查 SO1002 的原订单数量 | C2 返回 200；同一授权下 SO1003 被拒绝 |
| 查 BL-02 有哪些替代料，各是什么状态 | 真实 Neo4j 返回两条关系，ALT-01 已批准、ALT-02 已驳回 |
| 测算 SO1002 目标 350 的补货缺口，并给出执行依据 | 四行物料缺口，可按同一执行编号取回结构化证据；验收执行 `exe_67d3b8b7c41d4536821aa4e0451d3d18` |

也验证了代理拒绝无凭据请求，非 root 客户端可以完成 stdio 握手、工具发现和真实资产查询。上述验收针对协议和业务链路；目标 Harness 的模型选工具效果由挂载后验证。
