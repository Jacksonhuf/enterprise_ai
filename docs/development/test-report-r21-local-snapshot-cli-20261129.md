# R21 本地关键状态快照CLI专项（2026-11-29）

## 目标

将恢复演练中的临时复制逻辑落成可复用、只处理固定关键文件的本地运维脚本，避免操作者
手工遗漏取消、中止或执行恢复状态。

## 实现

`ontoexec/scripts/fg_local_snapshot.py`提供：

```text
create  --data-dir PATH --output PATH
verify  --snapshot PATH
restore --snapshot PATH --data-dir PATH --confirm
```

固定清单：

- 完成缓存、context receipt、event outbox；
- 取消请求、取消意图、协作中止；
- 同步in-flight日志、异步任务。

`create`：

- 输出目录必须不存在；
- 在同目录临时目录复制和计算SHA-256，完成后原子改名发布；
- manifest记录每个存在文件的大小/摘要及缺失文件；
- 缺少文件是明确空状态，不创建伪造空文件；
- 拒绝源文件或manifest通过符号链接绕过固定清单。
- 可选`--platform-db`通过SQLite在线backup生成`platform.db`，在快照内执行
  `PRAGMA integrity_check`并记录SHA-256/大小；旧JSON-only manifest保持兼容。
- 可选`--business-db`使用同一一致性流程生成`business.db`，可在同一manifest中同时
  验证平台库和模拟业务库。

`restore`：

- 必须先校验manifest结构、完整文件清单、大小和全部SHA-256；
- 未显式提供`--confirm`时零写入；
- 全部快照验证通过后才写目标临时文件、fsync并替换；
- 快照中缺失的文件不自动删除目标现有文件，避免把“快照时为空”误作删除授权；
- 错误输出固定，不回显路径、manifest或文件内容。
- 含平台库的快照必须通过`--target-platform-db`显式指定恢复目标；在全部JSON与平台库
  校验完成前不写任何目标。
- 含业务库的快照必须通过`--target-business-db`指定恢复目标；任一数据库或JSON校验失败
  时，两个数据库与JSON均不会开始恢复。
- `verify`只读校验manifest、全部JSON、平台/业务SQLite的摘要与完整性，返回文件数、
  缺失数和SQLite数据库数，不改写快照或恢复目标。

## 验证

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning -m unittest `
  tests.test_fg_local_snapshot_cli tests.test_r21_platform_db_backup_restore
```

结果：10项通过。覆盖创建/校验/显式恢复、独立verify、无确认零写入、损坏快照预验证、
已有输出保护、无效目标不创建、平台SQLite一致性备份/恢复和CLI错误不泄露路径或内容。

完整discovery：

```text
Ran 401 tests in 88.194s
OK (skipped=3)
```

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 平台库与模拟业务库分别为可选SQLite逻辑一致性备份；不备份MySQL、证据文件或密钥。
- 多文件恢复按文件原子替换，但整体不是跨文件/跨数据库原子事务；恢复过程中崩溃仍可能
  留下混合版本。
- 不提供加密、远端对象存储、保留期、RPO/RTO或生产权限控制。
- R21保持部分交付。
