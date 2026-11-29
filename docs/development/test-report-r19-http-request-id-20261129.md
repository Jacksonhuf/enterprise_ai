# R19 C2/G1出站请求ID测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮为D/E出站HTTP C2/G1调用增加X-Request-ID。不改变业务请求体、授权决策、
超时、响应上限或故障关闭语义。

依据：

- 通用协议要求HTTP请求携带X-Request-ID，用于跨服务关联。
- 同一业务执行应尽量沿用correlation request_id。
- 请求ID不是服务身份、权限或C2/G1业务字段。

## 2. 实现

- D2把envelope correlation_context.request_id传入适配器ctx。
- D1将同一correlation request_id传入G1 decision context。
- C2语义查询和G1授权决策HTTP请求发送X-Request-ID。
- 合法1—128位ID原样复用。
- 缺失或非法ID生成`request_`加32位hex。
- C2/G1业务JSON、超时、响应大小、重定向拒绝和G1 fail-closed不变。

## 3. 验证

新增适配器专项：

- C2复用合法correlation request_id。
- G1对非法request_id生成安全值。
- D1向G1 decision传递envelope correlation request_id。
- 既有C2/G1真实TCP成功及故障矩阵继续通过。

适配器/真实TCP/R19/订单核心关联26项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_http_adapters tests.test_fg_http_adapters_tcp tests.test_fg_r19_http_matrix tests.test_fg_integrated_orders_core
```

完整非pytest回归：

```text
85个测试文件
331/331通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时32.053秒、33.000秒、31.241秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批只用本机真实TCP夹具，不证明真实C2/G1提供方接受或保留该头。
- TLS、代理、多实例、生产SLO和联合UAT仍未验收。
- 请求ID不替代G1 decision、C2响应结构或业务幂等。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
