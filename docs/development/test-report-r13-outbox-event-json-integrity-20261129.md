# R13 outbox事件JSON完整性fail-closed专项（2026-11-29）

## 问题

outbox加载此前只检查`next_at`是有限数值，未检查`event`和`headers`内部JSON。
Python `json.loads`会接受NaN/Infinity扩展；损坏或人工修改的队列可能继续被重投，
违反F/G有限JSON约束，过深结构也可能造成无界递归处理。

## 实现

- 入队和加载共用同一事件完整性校验。
- `event`与`headers`递归只允许JSON null/bool/int/finite float/string/list/object。
- JSON解析拒绝重复对象键，禁止依赖“后者覆盖前者”的隐式行为。
- JSON嵌套最大64层，对象键必须为字符串。
- `event_id`与`outbox_id`限制1—128字符。
- 写入端使用`allow_nan=False`，禁止输出NaN/Infinity。
- 损坏队列保持原文件不变，健康与投递失败关闭；不自动清空、修复或跳过坏记录。
- 保留现有最小事件、旧`headers`记录和outbox批次格式。

## 验证

新增3项unittest：

- 直接入队NaN事件返回错误，且不创建outbox文件。
- 持久化NaN或超过64层的旧队列在加载时拒绝。
- 持久化重复`event_id`键时直接拒绝，不采用最后一个值。

R13 outbox/恢复/健康/直接完成事件关联回归：

```text
Ran 31 tests in 3.139s
OK
```

完整非pytest基线：

```text
89个测试模块
351/351通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮墙钟分别为39.201秒、35.182秒、36.461秒；`unittest`报告测试耗时分别为
37.148秒、33.037秒、34.341秒。五项契约/元数据门禁、R21告警端到端门禁、
`compileall`、`pip check`和`git diff --check`通过；245个改动/未跟踪文件秘密
模式扫描0命中。

## 边界

- 本批保护outbox文件加载/入队，不等同MySQL业务库与outbox单事务。
- 未执行真实G2/G4、生产磁盘故障、多实例竞争、断电或联合UAT。
