# R11 F/G 错误信封 Request ID 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐F/G错误响应顶层request_id及响应头一致性，修改限`fg_api.py`、错误协议
测试及开发文档。

依据：

- 冻结ErrorEnvelope要求request_id。
- Go trace对X-Request-ID的1—128安全字符规则。
- request_id不得作为身份或授权依据。

## 2. 实现

- 合法X-Request-ID需匹配`^[A-Za-z0-9_-]{1,128}$`，原样使用。
- 缺失/非法值时生成`request_`加32位小写hex。
- DeError与RequestValidationError响应的body和X-Request-ID响应头使用同一ID。
- 非法ID不回显，也不采用调用方任意字符串。
- 业务错误结构、HTTP状态和原生E接口保持不变。

## 3. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_request_validation_errors tests.test_fg_r19_http_matrix tests.test_fg_service_execution_contract tests.test_fg_direct_execution_contract tests.test_fg_discovery_contract tests.test_fg_boundary
```

结果：39项通过。覆盖合法ID透传、非法ID替换、body/header一致及错误文本不回显。

当前完整非pytest回归：

58个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`193/193` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- request_id仅用于追踪关联，不代表可信调用方身份。
- 本批不新增分布式trace、日志采集或生产告警接线。
- 真实代理/网关、Go客户端及ErrorEnvelope联合验证未在本机执行。
- pytest风格矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
