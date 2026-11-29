# R13 Event Outbox 存储锁测试报告

日期：2026-11-28（北京时间）

## 1. 范围

本轮仅强化 D/E 本地 JSONL event outbox 的存储层并发保护，不改变事件 Schema、
投递协议、重试次数、业务首次入队顺序或 G 接收权威。

依据：

- R13 本地 outbox 原子持久化与有限重试要求。
- AuditEvent、UsageEvent、EventReceipt 既有契约。
- D/E 单数据目录、单 flusher、本地事件文件权威边界。

## 2. 实现

`fg_events.py` 原由所有公开调用方持锁后访问 `_load_outbox/_save_outbox`，私有函数
自身没有锁。为避免未来新增调用路径遗漏，读写锁下沉到两个私有函数；均使用既有
`RLock`，已持锁调用保持可重入。原子写继续使用临时文件、`fsync` 和 `os.replace`。

本次不改变：

- 完成事件组先在单个本地文件提交中一起入队的行为。
- 网络投递不持有存储锁。
- flusher 回写时合并并发新增记录的行为。
- 8 次上限、退避、严格回执和原 event_id 重试。

同日补充稳定事件身份：`deliver_service_completion_events` 新增可选
`service_execution_id`。D/E 服务执行路径传入已确定的执行身份，审计与用量
事件 ID 分别稳定为 `audit-<service_execution_id>` 和
`usage-<service_execution_id>`，correlation 使用同一身份。无该参数的既有直接
调用保留生成兼容 ID 的行为。

## 3. 验证

新增 `tests/test_fg_outbox_store_lock.py`：

- 两个线程各追加 20 条事件。
- 第三线程并行读取 100 次投递汇总快照。
- 校验 40 条记录、40 个唯一 `outbox_id`、pending=40、无读取或替换异常。

新增 `tests/test_fg_completion_event_identity.py`：

- 捕获完成事件批量入队内容。
- 校验审计/用量 event_id 及 correlation 均使用调用方提供的稳定执行 ID。
- 经过真实 `execute_service_execution` 成功路径，校验其把同一执行 ID 传入
  完成事件投递，不依赖随机值。

事件回执边界：

- `EventReceipt` HTTP 响应最大 1 MiB。
- 超限回执按投递失败处理，不进入 JSON 解析或本地 DELIVERED 确认。
- 回归见 `tests/test_fg_event_receipt_bounds.py`。

专项连续 10 轮通过。随后纳入完整 D/E 非 pytest 测试集合，最终 130/130
连续 3 轮通过。

## 4. 未关闭事项

- 业务执行成功到完成事件组首次入队的事务缝隙仍开放。
- 真实 MySQL co-commit、生产多实例和跨系统 exactly-once 未验收。
- 生产 G 接收、消费完成、告警和 SLO 未验收。

R13 整体继续保持“开发中”。
