# R11/R21 完成缓存、outbox与取消能力运维状态一致性测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修正FGX-11运维状态与`/healthz`对可信完成缓存及事件outbox不一致的问题。
平台库可用但完成缓存损坏时，健康接口已返回DEGRADED，而运维状态此前仍可能报告D
为UP；outbox损坏或EXHAUSTED时E也可能仍显示UP。

依据：

- FGX-11必须反映模块关键存储状态，不能伪造健康。
- 完成缓存承载完成结果重放、恢复lookup与幂等查询；其不可用意味着D功能降级。
- 平台存储不可用才能把D报告为DOWN；局部缓存故障应为DEGRADED。

## 2. 实现

- `build_operations_status`新增completion cache输入。
- 完成缓存或context receipt不可用时D为DEGRADED；平台库不可用仍为DOWN。
- E模块状态保持独立，不因D缓存故障误报为DOWN。
- D摘要分别说明context receipt、完成缓存和集成业务库故障。
- `/healthz`、FGX-11和完成缓存健康字段使用一致可用性口径。
- outbox不可读或EXHAUSTED时E报告DEGRADED；普通PENDING仍可重试并保持UP。
- outbox错误不会暴露原始异常；模块摘要只说明投递不可用或耗尽。
- 取消请求或取消意图存储不可用时E降级，且两个取消能力声明均关闭。
- 完成事件恢复计数非零或未知时E降级，避免恢复悬挂时显示UP。
- 同步执行日志不可用时D降级；异步任务启用且存储不可用时E降级。
- 异步任务关闭时不读取/不依赖其存储状态，不将DISABLED误报为故障。
- 协作式中止启用且信号存储不可用时E降级；中止关闭时不依赖该存储。
- 中止关闭时健康字段为DISABLED，不读取损坏旧文件；烟测接受DISABLED或AVAILABLE。

## 3. 验证

新增专项：

- 平台库AVAILABLE、完成缓存UNAVAILABLE时，D为DEGRADED、E为UP。
- D摘要明确包含execution cache故障。
- outbox抛错或返回EXHAUSTED时，E为DEGRADED，D保持UP。
- 取消请求存储UNAVAILABLE时E为DEGRADED，EXECUTION_CANCEL和
  SERVICE_EXECUTION_CANCEL均为false。
- completion_event_recovery_pending=1时E为DEGRADED，摘要明确说明恢复待处理。
- sync journal UNAVAILABLE时D为DEGRADED、E为UP。
- 异步任务启用且存储UNAVAILABLE时E为DEGRADED、D为UP。
- 协作中止启用且信号存储UNAVAILABLE时E为DEGRADED、D为UP。
- 中止关闭且旧信号文件损坏时健康仍为200、字段为DISABLED，文件保持不变。
- 响应继续通过OperationsResponse Schema。

运维状态/健康关联通过。

完整非pytest回归：

```text
79个测试文件
317/317通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时32.885秒、33.115秒、31.817秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不改变外部C2/G1、A/B/C真实性或生产部署健康。
- 多实例共享状态、真实MySQL、SLO、PITR和联合UAT仍未验收。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- FGX-11 Go capture和完整生产告警仍OPEN；R11/R21保持开发中或部分交付。
