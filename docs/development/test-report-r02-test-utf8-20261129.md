# R02 非pytest测试源码UTF-8读取测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮只收口仍使用系统默认编码读取文本的16个非pytest测试文件。不改变测试数据、
断言、业务代码、API或接口矩阵。

依据：

- 仓库契约JSON和说明含中文，要求语言无关地按UTF-8读取。
- Windows非UTF-8进程默认编码可能为GBK。
- 测试门禁不能在显式`PYTHONUTF8=1`下通过、却依赖该环境设置。

## 2. 实现

- 对16个测试文件的无参`Path.read_text()`机械增加`encoding="utf-8"`。
- 以下内容保持不变：
  - 测试输入与断言；
  - 业务代码；
  - JSON转义写策略；
  - outbox/fixture字节内容。
- 应用运行时代码现有UTF-8/UTF-8-SIG显式读取不在本批扩大修改。

## 3. 验证

在关闭Python UTF-8模式后执行完整非pytest回归：

```powershell
$env:PYTHONUTF8='0'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
$modules = Get-ChildItem -LiteralPath 'tests' -Filter 'test_*.py' |
  Where-Object {
    Select-String -LiteralPath $_.FullName `
      -Pattern 'unittest\.TestCase|IsolatedAsyncioTestCase' -Quiet
  } |
  ForEach-Object { 'tests.' + $_.BaseName }
for ($round = 1; $round -le 3; $round++) {
  & $python -W 'error::ResourceWarning' -m unittest -q @modules
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
```

结果：

```text
85个测试文件
331/331通过
连续3轮，退出码均为0
PYTHONUTF8=0
ResourceWarning提升为错误
```

三轮分别耗时31.940秒、33.015秒、32.095秒。

四项R02/R18契约门禁在`PYTHONUTF8=0`下通过；Python `compileall`、
`pip check`（`No broken requirements found.`）与`git diff --check`通过。

## 4. 边界与后续

- 本批不证明所有历史脚本均显式UTF-8；R02/R18 CI使用脚本已单独验证。
- 当前环境无pytest、Go工具链和前端node_modules；相关门禁未执行。
- 真实MySQL/多实例、SLO和联合UAT仍未验收。
- R02字段/Figma与R18视觉交互缺口不因编码修复关闭。

## 5. 后续全量复核

在新增严格JSON、健康探测及CI脚本回归后，测试源码增加AST门禁，要求所有
`read_text/write_text`显式声明编码。2026-11-29再次以`PYTHONUTF8=0`执行当前完整
非pytest集合：

```text
90个测试文件
370/370通过
单轮退出码0
ResourceWarning提升为错误
墙钟45.128秒
```

该轮证明当前完整测试集合及其中启动的关键子进程不依赖进程UTF-8默认模式。
连续三轮稳定性基线仍在`PYTHONUTF8=1`下维护；本记录不声称所有历史脚本、真实
pytest、Go/前端或生产环境均已完成编码验收。
