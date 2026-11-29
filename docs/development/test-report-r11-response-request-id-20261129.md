# R11 全响应请求ID关联头测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮统一F/G所有HTTP响应的`X-Request-ID`关联头，不改变成功业务Schema、错误信封
字段、身份或授权规则。

依据：

- 通用协议要求每个请求携带合法X-Request-ID，并用于关联追踪。
- 重试产生新request_id，但业务调用保持同一幂等键。
- 请求ID不是身份、权限、幂等键或恢复凭据。

## 2. 实现

- F/G应用增加HTTP响应中间件。
- 成功、业务错误、认证错误、请求验证错误和框架405等响应统一回写
  `X-Request-ID`。
- 已有响应头由错误处理器生成时保留，不重复随机化。
- 合法调用方ID原样回显；缺失或非法ID生成安全`request_`加32位hex。
- 非法原值不回显到响应头或body。
- 仅作用于F/G app，原生D/E接口不在此范围。

## 3. 验证

新增2个unittest，覆盖：

- health成功响应回显合法ID。
- POST-only路由的405响应回显合法ID。
- 缺失和含空格/标点的非法ID被安全替换。
- 认证和请求验证既有错误头测试继续通过。

完整非pytest回归：

```text
81个测试文件
321/321通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时29.482秒、31.147秒、30.704秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不证明真实代理/网关保留该头，也不证明Go ingress capture。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行真实MySQL/多实例、SLO或联合UAT。
- request_id仍不作为身份、授权或幂等凭据；R11整体保持开发中。
