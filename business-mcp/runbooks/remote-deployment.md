# 远端业务 MCP 部署和验收

目标：独立部署于开发服务器，不覆盖或停止现有 D/E 服务。已知环境的预部署状态见[仓库验收记录](../../docs/development/enterprise-business-mcp.md#远端接入与验收)。

## 启用前

1. 通过服务器控制台或可信管理员确认登录账号与 SSH 主机指纹，严格校验主机身份。核对现有服务端口、部署目录、防火墙及 DNS；未经备份不重启现有业务进程。
2. 先核对后端能力及委托授权。开发服务器健康接口曾报告 C2 为 `mock`，不能当作真实 SQL 或 Neo4j 的验收证明。分别验证 A4 发现与上下文、C2 实体查询、C1 图数据和 D/E 服务及凭据；不把演示数据冒充真实结果。
3. 设置独立的服务账号，把已审查的 `business-mcp` 目录部署到 `/opt/enterprise-business-mcp/business-mcp`，将其中声明的 Python 依赖安装到专用 `/opt/enterprise-business-mcp/venv`；不需要部署 `ontoexec/` 或 `backend/` 源码。受信操作员另行配置回环代理，提供针对已授权应用和用户、限时且按用途签发的委托。服务凭据和平台签名密钥不得交给客户端，也不得使用本机 demo 签发器作为公网身份系统。

## 回环代理

启用之前须核对同一条授权链：授权用户、发布应用、A4 资产与 C2 配置的租户及绑定必须一致；发布引用不能代替当前执行授权。分别确认 C1 图能力接口、C2 取数、D/E 服务版本及证据查询。若使用既有环境的 C2 manifest 或发布配置，先做只读核对；有跨租户或未绑定资产时另行配置独立试用应用，不改变现有应用的范围以消除拒绝。

从独立目录运行 `/opt/enterprise-business-mcp/venv/bin/python -m business_mcp.mcp_broker`，用 `COGNARA_MCP_BROKER_CONFIG` 指定代理进程可读的私有 JSON 配置文件。已有部署沿用原配置和权限，只切换工作目录和模块名；不要将配置、凭据或签发器放进源码。配置字段如下：

| 字段 | 来源与约束 |
|---|---|
| `de_url`, `abc_url` | 已有受控服务的 HTTPS origin 或 HTTP 回环 origin，不含路径或账号信息 |
| `service_token`, `client_token` | 上游服务凭据、独立的回环客户端凭据（43–128 个 ASCII 字母、数字、`_` 或 `-`） |
| `expires_at` | UTC Unix 秒，晚于当前时间、距启动不超过一小时、不晚于最早到期的委托 |
| `release_id`, `turn_id` | 与签发委托一致；调用业务服务时必填 |
| `tools`, `delegations` | 已授权的 MCP 工具名称列表；按工具用途提供 `application_turn`、`application_configuration`、`evidence_read` 委托 |
| `query_catalog`, `service_refs`, `port` | 可选；按资产 ID 索引的已授权 C2 `{config, selectors}`、授权 `{service_id, version}` 列表和回环端口（默认 `18770`） |

持续部署使用 [`enterprise-business-mcp-broker.service`](../deploy/enterprise-business-mcp-broker.service)。为代理和 HTTP 入口分别创建无登录权限的 `enterprise-mcp-broker` 和 `enterprise-mcp` 服务账号；代理的配置由 systemd `LoadCredential` 注入，HTTP 入口不读取这份上游授权。先以受批准的委托配置 `broker.json` 并验证代理真实调用，再启动 HTTP 单元。HTTP 单元的 `broker-client-token` 必须与代理的 `client_token` 匹配；公网客户端使用另一个入口令牌。所有源凭据文件由管理员保存，权限 `0600`。代理到期正常退出，不自动重启或自行签发；续签时由操作员替换私有凭据并重新加载，保留客户端 URL。单元模板可用 `systemd-analyze verify` 检查，检查通过不代表运行时授权或业务数据通过。

## HTTPS 入口

目标开发机实测为 systemd 239，不支持 `LoadCredential`。该机应使用 [`systemd-239` 单元](../deploy/systemd-239/)，不要混用上面的新版本凭据注入模板。将 `/etc/enterprise-business-mcp` 设为管理员可写、服务账号可穿越；其下 `broker`、`http` 分别由对应服务账号拥有、权限 `0700`，私有文件由对应账号拥有、权限 `0600`。凭据内容不写进单元、启动参数或源码。HTTP 账号不可读取 `broker/broker.json`；代理账号也无需读取 HTTPS 入口令牌。

- [`enterprise-business-mcp-http.service`](../deploy/enterprise-business-mcp-http.service) 仅启动回环 HTTP 入口；它并不启动回环业务代理。先验证受信代理能在 `127.0.0.1:18770` 正常访问受控上游，再启用入口。按机器实际目录及 Python 环境调整单元。systemd 的 `LoadCredential` 将两个不同的令牌分别提供给进程；源文件由管理员独立配置并设为 `0600`，不得纳入源码。
- 将 [`Caddyfile.example`](../deploy/Caddyfile.example) 的占位域名改成已验证域名，或在已有 HTTPS 反代中合并同等 `/mcp` 路由。只公开 HTTPS；不用自签证书绕过客户端校验，不对外开放两个回环监听端口。代理等待时间须覆盖 MCP 的长耗时工具。
- 此模板适合一个已授权试用范围。不同人员若不应共用同一授权身份，应分别部署授权绑定，或接入实际身份与委托签发流程后再开放；不要传阅同一个试用令牌。

### 现有 Cloudflare Tunnel 的路径规则

确认业务代理和回环 HTTP 上游已经可用之后，由现有 Tunnel 管理员对 `app.bennusoar.com` 添加独立路径规则 `^/mcp$`，上游为 `http://127.0.0.1:18771`，置于同一主机的通用页面规则之前。保留主机默认路由，不替换 `/assets/ontology-models`，不另行开放机器的 18770/18771。部署前先记录现有规则，以便仅撤销新增条目。

验收同时确认两件事：原页面仍返回 HTML；`POST https://app.bennusoar.com/mcp` 在不带凭据时应为 401，而带独立客户端令牌的 `initialize` 必须返回包含 `protocolVersion` 的 JSON-RPC 响应。**200 HTML 是落入旧站点，不是 MCP 成功。** 用户的 Bearer 头必须能送到 MCP；若 Tunnel 前另有访问控制，先确认目标客户端支持该控制层，不取消任一层认证以迁就客户端。

## 验收和客户端接入

1. 从服务器外确认 HTTPS 证书和域名匹配；不带凭据的初始化应返回 401，其他路径不可访问。验证回环端口未暴露。
2. 使用单独发给试用者的入口令牌，在客户端选择 **Streamable HTTP**，填 `https://<已验证域名>/mcp`，设置请求头 `Authorization: Bearer <入口令牌>`。若客户端不支持带请求头的 HTTP MCP，先确认客户端支持的认证方式，不改成匿名。
3. 逐项确认握手、工具列表、真实订单查询、图读取、补货服务、证据回查及越界拒绝；记录实际执行编号和数据范围。先用一台异机客户端实测，再交付连接配置。
4. 回退只移除本次新增的 HTTPS 路由、关闭新增入口和代理并撤掉对应试用凭据；保留现有 D/E、F/G 和业务库。

在异机的 `business-mcp` 目录运行 `python deploy/smoke_http.py https://<已验证域名>/mcp --token-file <私有令牌文件>`，复验 TLS、匿名拒绝、握手、工具列表及非空授权资产发现。此脚本不替代关系、图查询及业务服务的验收。
