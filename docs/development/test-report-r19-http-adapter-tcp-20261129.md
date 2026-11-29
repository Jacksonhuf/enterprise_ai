# R19 C2/G1 HTTP 适配器真实 TCP 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮用本机`ThreadingHTTPServer`建立真实TCP连接，验证C2/G1 HTTP适配器的成功、
超时和异常响应行为，补充原Mock专项。不修改生产适配器代码或外部系统。

依据：

- R19可重复超时/不可用故障矩阵要求。
- Mock不能替代真实组件PoC；本机TCP可证明HTTP栈行为，但不能证明真实C2/G1业务。

## 2. 测试行为

- C2成功响应经真实HTTP规范化rows、row_count、columns和sparql摘要。
- C2处理器延迟超过客户端timeout时返回EXECUTION_TIMEOUT，retryable=true，
  错误不包含服务URL。
- C2 HTTP 504映射EXECUTION_TIMEOUT，HTTP 500映射EXECUTION_ERROR。
- C2无效JSON和超过响应上限均返回安全EXECUTION_ERROR。
- C2只有2xx可进入JSON成功解析；3xx即使带合法JSON也返回EXECUTION_ERROR。
- C2要求rows为对象数组、row_count为非负整数且与rows长度一致、columns/meta为
  正确结构；畸形error对象转为固定安全错误。
- G1返回503时fail-closed为DENY，不回显上游错误正文。
- G1返回无效JSON或超过响应上限时fail-closed为DENY，不回显原始响应。
- G1非2xx（含带合法ALLOW JSON的302）一律DENY。
- G1 decision必须为ALLOW/DENY，obligations如存在必须为数组，否则DENY。
- 测试服务仅绑定127.0.0.1随机端口，测试结束关闭服务器和线程。

## 3. 验证

新增13个真实TCP unittest：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_http_adapters_tcp tests.test_fg_http_adapters
```

真实TCP与既有Mock适配器专项共23项通过。

当前完整非pytest回归：

```text
67个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 本机HTTP夹具不是真实C2 ontop查询服务或G1授权服务，不证明其API/版本/数据范围。
- 不等同生产网络、代理、TLS、证书轮换、双实例或SLO验收。
- 未执行真实Go/MySQL/多实例或联合UAT；本机无pytest。
- R19/R12继续保持开发中。
