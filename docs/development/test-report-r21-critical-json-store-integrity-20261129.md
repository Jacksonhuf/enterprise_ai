# R21关键本地JSON严格读写专项（2026-11-29）

## 问题

`fg_json_store`原先只封装原子写入；各关键状态模块直接使用Python默认
`json.loads`。重复对象键采用后者覆盖、NaN/Infinity被接受、过深结构可在读取时
被继续解释，导致完成缓存、context receipt及取消状态可能出现歧义或非标准数据。

## 实现

- `read_json`统一使用重复键拒绝hook和非有限常量拒绝hook。
- 读取/写入共同校验JSON null/bool/int/finite float/string/list/object。
- 对象键必须为字符串，嵌套最多64层，根必须为对象。
- 原子写入使用`allow_nan=False`；非法新数据不替换已有文件。
- 完成缓存、context receipt、中止信号、取消请求、取消意图、异步任务和
  in-flight journal迁移到共享读写器。
- SQLite任务envelope/result、证据payload、服务definition和发布auth_policy列
  使用同一严格加载/序列化器。
- 角色策略、资产目录、冻结契约、bootstrap示例服务和审计JSONL迁移到共享严格
  读写器；bootstrap资产/角色写入改为原子UTF-8路径。
- 上游接入状态缓存改为严格原子写入，非法统计不覆盖已有有效缓存。
- 静态检查`ontoexec/app`，除共享严格解析器和受控outbox外禁止重新引入
  `json.load/json.loads/json.dump`。
- 平台库健康以只读URI抽查每表最多100行JSON列；非对象根、重复键、非有限值或
  超深结构使状态UNAVAILABLE。
- 场景库健康按当前数据源检查全部必需业务表，修正本地单数`customer_order`
  与固定查询复数`customer_orders`不一致；上游模式允许缺少可选document补充表。
- 场景库健康同时核对每张必需表的全部映射列，缺列即UNAVAILABLE。
- `/healthz`对损坏平台JSON执行黑盒失败关闭，不泄露task ID、NaN、表名或临时路径。
- 损坏文件不被自动清空、修复或跳过；对应健康探测明确UNAVAILABLE。

## 验证

新增12项unittest：

- 重复键和NaN读取拒绝。
- 过深文档读取拒绝。
- 非有限写入失败且保留原文件。
- 完成缓存重复键不可用。
- context receipt非有限值不可用。
- cancel/abort/intent损坏文档均不可用。
- async task重复键及in-flight非有限值均不可用。
- 字符串序列化拒绝NaN。
- SQLite损坏JSON列读取拒绝，非有限服务定义写入不落库。
- 资产重复键、角色NaN和契约重复键文件读取失败关闭。
- 上游缓存非有限状态写入失败且保留原文档。
- 应用JSON解析集中化防回退门禁通过。

严格JSON专项：

```text
Ran 12 tests in 0.293s
OK
```

平台库健康专项6项通过，其中新增：

- 任务envelope含NaN时数据库UNAVAILABLE。
- 服务definition含重复键时数据库UNAVAILABLE。
- 本地CSV必需表完整时AVAILABLE，缺少任一表时UNAVAILABLE。
- 必需表存在但缺少映射列时UNAVAILABLE。
- 损坏平台JSON的HTTP响应只暴露安全模块状态，不暴露底层解析细节。

完整非pytest基线：

```text
90个测试模块
375/375通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮墙钟分别为49.457秒、49.199秒、49.511秒；`unittest`报告测试耗时分别为
47.208秒、46.513秒、46.704秒。五项契约/元数据门禁、R21告警端到端门禁、
`compileall`、`pip check`和`git diff --check`通过；264个改动/未跟踪文件秘密
模式扫描0命中。

## 边界

- `fg_sync_runtime`仅管理文件锁，不持有JSON文档；本批已覆盖全部已知关键执行状态
  JSON文档。
- 本机文件保护不等同真实MySQL事务、PITR、多实例共享存储或联合UAT。
