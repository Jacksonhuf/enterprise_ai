# R05–R08 独立 MySQL 关系矩阵（2026-12-01）

## 环境

- MySQL 8.4.13 隔离容器；
- Go 1.26.0 / Linux amd64；
- `COGNARA_REQUIRE_MYSQL_TESTS=1`，不允许无 DSN 时跳过；
- 数据库由测试自行创建 `cognara_test_*` 临时 schema，结束后剩余数为 0；
- 使用演示业务夹具，不是生产数据库或生产运维窗口。

## 覆盖

应用包 `TestR20Schema8*` 共 6 项：

- 双存储草稿 CAS；
- 并发 usage 追加；
- 异常状态串行化；
- 治理主要分页查询的 index explain；
- schema8 导出、隔离库导入、双连接读回；
- 背靠背 Session writer 创建。

API 包 `TestR20Schema8*` 共 43 项，覆盖：

- 应用草稿、检查、首次/并发发布及模板复制；
- 授权创建/撤权竞态、Session 创建/重命名和双宿主读；
- 消息持久化、撤权脱敏、Continue Stream 重放与断连恢复；
- settings profile/general/public CAS；
- 异常状态 CAS、usage 分页、审计与混合读写烟雾；
- 并行治理读、消息分页、双宿主 ready 与负载梯度。

`TestR07Schema8*` 另补 2 项 usage 关系分页和撤权历史脱敏用例。

## 结果

```text
applications / TestR20Schema8*   ok  113.115s
api / TestR20Schema8*            ok  766.785s
api / TestR07Schema8*            ok   32.747s
remaining cognara_test_* schemas  0
```

首次 API 全组使用 Go 默认 10 分钟超时，在第 43 项开始后触发测试总时限；清理测试
schema 后以 `-timeout=25m` 原样重跑整组通过。该次超时不登记为业务失败，也不以局部
重跑替代完整结果。

## 边界

- 未执行生产或 staging 的受控 plan→apply；
- 未使用两台真实主机、生产连接池、TLS、网络故障或正式备份；
- 未完成 R21 运维签核、SLO/RPO/RTO 实测；
- 不关闭 R05–R08，不提升为生产就绪。

本次结果证明当前代码在独立 MySQL 8.4 上通过关系读写、迁移/重启前置、CAS 与并发
回归，为后续 production apply 和 R20 多机验收提供了可重复的本地门禁。
