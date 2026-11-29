# R21 执行异常输出保护测试报告

日期：2026-11-29（北京时间）

## 1. 范围

验证 D/E 对未预期下游异常的对外错误输出不包含底层异常文本、私有路径、
数据库信息或其他不可控内容。不改变错误码、业务状态或恢复语义。

依据：

- `docs/development/fg-ae-contracts.md` 的输出保护与 D3 证据隔离要求。
- `modules/ontologymodel/AGENTS.md` 的秘密不得进入日志和调用结果要求。
- R21 运维可观测性的安全输出边界。

## 2. 修复

- D2 未预期异常：
  - 错误码保持 `EXECUTION_ERROR`。
  - 消息固定为“下游执行失败”。
  - detail 只保留已知 adapter 标识。
- D 总门面未预期异常：
  - 错误码保持 `INTERNAL_ERROR`。
  - 消息固定为“未预期执行异常”。
- 异步 worker 未预期异常：
  - 任务状态保持 FAILED。
  - 错误消息固定为“异步任务执行异常”。

以上路径不再拼接原始异常对象。

## 3. 测试

新增 `tests/test_fg_error_redaction.py`：

- D2 注入包含私有路径和 token 的 RuntimeError，输出不含敏感文本。
- 异步任务注入包含 password 的 RuntimeError，持久任务错误不含敏感文本。

两项通过。HTTP C2/G1 适配器的安全摘要测试继续通过。
G1 空/非法/非对象响应也验证为固定 DENY，解析异常不进入执行错误。
C2 非法/非对象响应统一返回安全 `EXECUTION_ERROR` 并保留 adapter 标识，
不输出原始响应正文。
C2 响应体上限 2 MiB，G1 决策响应上限 64 KiB；超限不会继续进入业务传播。
F/G 授权回调响应上限 64 KiB，超限固定授权拒绝且不执行业务。
事件接收回执上限 1 MiB，超限不会进入 JSON 解析或 DELIVERED 确认。
D3 证据的 `plan` 与 `steps`、`rules_applied` 一样执行递归字段脱敏；
客户名和电话只保留首尾，主体 user_id 保留前 6 位。
password/passwd/token/access_token/refresh_token/authorization/secret/
client_secret/credential(s) 等秘密字段改为全量星号掩码，不保留首尾。
并覆盖 apiKey/api_key、privateKey/private_key、database_url、DSN、
connection_string、Cookie 和 sessionToken 等 camelCase/下划线变体。

## 4. 未关闭事项

- 真实组件日志、APM、告警和日志关联验收。
- 生产 secret manager、轮换和权限审计。
- 真实 MySQL/多实例与联合 UAT。

R21 整体继续保持部分交付。
