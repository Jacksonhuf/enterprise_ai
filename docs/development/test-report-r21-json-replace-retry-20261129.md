# R21 JSON原子替换瞬时占用重试专项（2026-11-29）

## 问题

完整回归曾出现一次`context receipt`并发健康读取瞬时UNAVAILABLE，单独连续重跑均通过。
共享JSON写入已使用同目录临时文件+fsync+`os.replace`，但Windows文件索引/杀毒扫描可在
替换瞬间短暂占用目标文件并返回`PermissionError`。调用方此前直接将该瞬时占用投影为
存储不可用。

## 实现

- 在共享`write_json`中加入有界替换重试；
- 仅重试`PermissionError`，不吞掉格式、类型、磁盘或权限配置错误；
- 最多5次，退避10/20/40/80ms；
- 永久失败仍向调用方抛出，原目标文件保持不变；
- 每次尝试复用已fsync完成的同目录临时文件，成功后统一清理，不产生部分JSON；
- 其他JSON调用方无需各自实现平台差异重试，继续共享严格序列化和原子写入。

## 验证

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning -m unittest `
  tests.test_fg_json_store_integrity `
  tests.test_fg_small_json_store_lock.SmallJSONStoreLockTests.test_context_receipt_concurrent_issue_and_health
```

结果：15项通过。新增测试覆盖：

- 前两次`PermissionError`后第三次成功，原内容被完整替换；
- 永久`PermissionError`重试5次后抛出，原文件字节不变；
- 失败路径不残留临时文件。

`context receipt`并发issue/健康读取连续5轮通过。

完整discovery：

```text
Ran 399 tests in 100.717s
OK (skipped=3)
```

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 重试只缓解短暂共享冲突，不提供跨进程文件锁或共享目录一致性。
- Windows断电目录项持久性、磁盘满、网络文件系统和多实例JSON共享仍未验收。
- 生产MySQL/PITR、RPO/RTO、Prometheus抓取和联合UAT仍待，R21保持部分交付。
