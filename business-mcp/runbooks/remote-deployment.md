# 远端业务 MCP 部署和验收

目标：独立部署于开发服务器，不覆盖或停止现有 D/E 服务。当前仅准备部署模板，未在远端启用。

## 启用前

1. 通过服务器控制台或可信管理员确认登录账号与 SSH 主机指纹，严格校验主机身份。核对现有服务端口、部署目录、防火墙及 DNS；未经备份不重启现有业务进程。
2. 先核对后端能力及委托授权。开发服务器健康接口曾报告 C2 为 `mock`，不能当作真实 SQL 或 Neo4j 的验收证明。分别验证 A4 发现与上下文、C2 实体查询、C1 图数据和 D/E 服务及凭据；不把演示数据冒充真实结果。
3. 设置独立的服务账号，把已审查的 `business-mcp` 目录部署到 `/opt/enterprise-business-mcp/business-mcp`，将其中声明的 Python 依赖安装到专用 `/opt/enterprise-business-mcp/venv`；不需要部署 `ontoexec/` 或 `backend/` 源码。受信操作员另行配置回环代理，提供针对已授权应用和用户、限时且按用途签发的委托。服务凭据和平台签名密钥不得交给客户端，也不得使用本机 demo 签发器作为公网身份系统。

## 回环代理

从独立目录运行 `/opt/enterprise-business-mcp/venv/bin/python -m business_mcp.mcp_broker`，用 `COGNARA_MCP_BROKER_CONFIG` 指定代理进程可读的私有 JSON 配置文件。已有部署沿用原配置和权限，只切换工作目录和模块名；不要将配置、凭据或签发器放进源码。配置字段如下：

| 字段 | 来源与约束 |
|---|---|
| `de_url`, `abc_url` | 已有受控服务的 HTTPS origin 或 HTTP 回环 origin，不含路径或账号信息 |
| `service_token`, `client_token` | 上游服务凭据、独立的回环客户端凭据（43–128 个 ASCII 字母、数字、`_` 或 `-`） |
| `expires_at` | UTC Unix 秒，晚于当前时间、距启动不超过一小时、不晚于最早到期的委托 |
| `release_id`, `turn_id` | 与签发委托一致；调用业务服务时必填 |
| `tools`, `delegations` | 已授权的 MCP 工具名称列表；按工具用途提供 `application_turn`、`application_configuration`、`evidence_read` 委托 |
| `query_catalog`, `service_refs`, `port` | 可选；按资产 ID 索引的已授权 C2 `{config, selectors}`、授权 `{service_id, version}` 列表和回环端口（默认 `18770`） |

## HTTPS 入口

- [`enterprise-business-mcp-http.service`](../deploy/enterprise-business-mcp-http.service) 仅启动回环 HTTP 入口；它并不启动回环业务代理。先验证受信代理能在 `127.0.0.1:18770` 正常访问受控上游，再启用入口。按机器实际目录及 Python 环境调整单元。systemd 的 `LoadCredential` 将两个不同的令牌分别提供给进程；源文件由管理员独立配置并设为 `0600`，不得纳入源码。
- 将 [`Caddyfile.example`](../deploy/Caddyfile.example) 的占位域名改成已验证域名，或在已有 HTTPS 反代中合并同等 `/mcp` 路由。只公开 HTTPS；不用自签证书绕过客户端校验，不对外开放两个回环监听端口。代理等待时间须覆盖 MCP 的长耗时工具。
- 此模板适合一个已授权试用范围。不同人员若不应共用同一授权身份，应分别部署授权绑定，或接入实际身份与委托签发流程后再开放；不要传阅同一个试用令牌。

## 验收和客户端接入

1. 从服务器外确认 HTTPS 证书和域名匹配；不带凭据的初始化应返回 401，其他路径不可访问。验证回环端口未暴露。
2. 使用单独发给试用者的入口令牌，在客户端选择 **Streamable HTTP**，填 `https://<已验证域名>/mcp`，设置请求头 `Authorization: Bearer <入口令牌>`。若客户端不支持带请求头的 HTTP MCP，先确认客户端支持的认证方式，不改成匿名。
3. 逐项确认握手、工具列表、真实订单查询、图读取、补货服务、证据回查及越界拒绝；记录实际执行编号和数据范围。先用一台异机客户端实测，再交付连接配置。
4. 回退只移除本次新增的 HTTPS 路由、关闭新增入口和代理并撤掉对应试用凭据；保留现有 D/E、F/G 和业务库。

在异机的 `business-mcp` 目录运行 `python deploy/smoke_http.py https://<已验证域名>/mcp --token-file <私有令牌文件>`，复验 TLS、匿名拒绝、握手、工具列表及非空授权资产发现。此脚本不替代关系、图查询及业务服务的验收。
