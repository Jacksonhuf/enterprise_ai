# R09/R13 身份分类与完成缓存并发加固报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复两个独立但均由完整回归确认的本地正确性问题：

- 可信principal结构或字段错误被误报为403。
- Windows下完成缓存私有保存入口未自带锁，偶发与读取/原子替换竞争。

依据：

- 正式协议身份失效为401 AUTHENTICATION_REQUIRED，无权为403。
- 完成缓存是可重入的本地原子文档，所有直接读写入口都必须自保护。
- 测试失败必须在存储层修复，不能通过放宽断言或吞掉异常绕过。

## 2. 修复

### R09身份分类

- `validate_principal_context`对非法tenant_id、actor_user_id和可选ID统一返回
  401 AUTHENTICATION_REQUIRED。
- 已认证主体缺少执行application_id仍返回403 AUTHORIZATION_DENIED。
- G1明确拒绝仍为403；身份字段格式错误不再与“已认证但无权”混淆。
- HTTP测试覆盖tenant=0、空actor和非法application_id。

### R13本地JSON并发

- 完整回归首次复现Windows `PermissionError(13)`。
- 根因是完成缓存`_save`可被私有测试/恢复路径直接调用，但自身未持有
  `_write_lock`。
- 锁已下沉到完成缓存`_save`；`save_completed`、清理标记等外层RLock调用可安全重入。
- 同一原则扩展到同步执行日志、异步任务、取消请求/意图、中止信号和上下文回执的
  私有读写入口，所有RLock均可重入。
- 完成缓存并发专项连续10轮通过；小型JSON、异步和完成缓存组合专项连续5轮通过。
- 回执签发与存储健康并发读写新增专项，验证100次签发和100次健康读取无异常，最终
  100条记录完整。

## 3. 验证

身份/认证/边界/真实TCP回调相关专项通过。

完成缓存并发专项：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
1..10 | ForEach-Object {
  & $python -W 'error::ResourceWarning' -m unittest -q tests.test_fg_idempotency_store_lock
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
```

结果：10/10轮通过。

完整非pytest回归：

```text
79个测试文件
309/309通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时29.038秒、30.440秒、31.063秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 当前锁只覆盖单进程线程；跨进程共享JSON和MySQL原子事务仍未验收。
- 本批不改变SSO/JWT发行、真实撤销或密钥轮换能力。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行Go双进程、真实MySQL多实例、SLO或联合UAT。
- R09/R13整体保持部分实现或开发中。
