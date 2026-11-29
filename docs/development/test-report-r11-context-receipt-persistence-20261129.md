# R11/R21 上下文回执持久化与健康测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将直接`BASIC_METRIC`的`context_receipt`从进程内字典迁移为非秘密、原子的
本地JSON验证存储，并纳入健康与烟测门禁。不改变FGX-04响应Schema、FGX-06
preconditions契约、主体/目标/级别绑定或5分钟有效期。

依据：

- `docs/development/fg-ae-contracts.md`的context_receipt绑定要求。
- D/E当前使用显式数据目录和原子JSON验证存储的既有实现边界。
- 生产目标仍为MySQL；本轮不将本地文件存储冒充多实例或持久授权。

## 2. 实现

- 新增`app.fg_context_receipt`本地验证存储：
  - 只保存tenant_id/actor_user_id/application_id、资产版本、级别和过期时间。
  - 回执ID使用完整128位UUID十六进制，不截断随机熵。
  - 使用进程锁、临时文件、fsync和原子替换。
  - 每次读取以文件为权威，签发和校验时清理过期项。
- `fg_support`保留原签发/校验API，内部改为调用持久存储。
- 文件不存在或无有效记录时仍未UNKNOWN/INVALID_REQUEST语义。
- 存储不可读、JSON损坏、根节点/记录非对象或到期时间非法时失败关闭，不签发新回执。
- `/healthz`新增`context_receipt_store_status`；不可用返回503 DEGRADED。
- D/E烟测要求该字段为AVAILABLE，缺失或异常均阻止成功。
- 健康探针不修复/改写损坏文件，不返回路径、主体、回执ID或原始异常。

## 3. 验证

新增receipt专项：

- 父进程签发receipt，新Python进程读取同一数据目录并成功校验，证明不依赖进程内存。
- 将持久记录级别改为STANDARD后校验返回INVALID_REQUEST。
- 将到期时间改为过去后校验返回INVALID_REQUEST，并确认持久库删除该记录。
- 写入损坏JSON后返回安全INTERNAL_ERROR，原损坏字节保持不变。

新增健康专项：

- 回执库损坏时`/healthz`返回503。
- `context_receipt_store_status=UNAVAILABLE`。
- 响应不包含存储中的私有文本。
- 根节点、principal、资产版本和level等结构畸形均失败关闭，有效JSON不会绕过
  健康检查。
- 健康检查读取含过期记录的合法库时返回AVAILABLE，且原文件字节保持不变，证明
  探针不执行清理或写入。
- FGX-11在平台库可用但回执库不可用时将D报告为DEGRADED，E保持UP。

receipt/资产上下文/健康/运维状态/直接执行关联37项通过。

完整非pytest回归：

```text
76个测试文件
293/293通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时32.808秒、32.363秒、33.137秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本地JSON不是生产MySQL共享回执库，不提供跨主机的分布式过期索引或事务一致性。
- 未执行真实MySQL、多实例、备份/PITR、SLO、Go Runtime或联合UAT。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 回执表示受权执行上下文快照，不是长期授权、发布许可或远端执行保证。
- R11/R21继续保持开发中或部分交付。
