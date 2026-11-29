# R11 FGX-03/05 发现接口正式响应测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收口FGX-03资产发现与FGX-05服务发现的请求ID、成功Schema和正式错误信封，
不改变已有请求字段校验、目录内容、权限过滤或分页语义。

依据：

- `contracts/api/fg-ae-v0.3.json`的DiscoverAssets/DiscoverServices Response。
- R11逐操作契约及R21安全错误输出要求。

## 2. 实现

- 两个发现路由强制合法X-Request-ID。
- 资产发现成功结果通过DiscoverAssetsResponse Schema。
- 服务发现成功结果通过DiscoverServicesResponse Schema。
- DeError返回固定ErrorEnvelope，只含code/message/retryable。
- 普通Exception返回500安全INTERNAL_ERROR，不回显异常文本。
- 无效请求仍在资源授权/目录筛选前返回400。
- 合法发现仍按原有当前权限过滤，不因Schema验证扩大可见范围。

## 3. 验证

新增2个unittest并强化既有分页测试，发现契约专项7项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_discovery_contract
```

覆盖请求字段/类型、空body、缺失请求ID、两种成功分页Schema、正式错误信封及
意外异常安全500。

当前完整非pytest回归：

```text
66个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 当前资产目录为本地F/G验证夹具，不证明真实A目录权威或多租户规模。
- 服务发现只覆盖已发布内部服务，不证明外部服务目录。
- 未执行真实Go/MySQL/多实例或联合UAT；本机无pytest。
- R11整体继续保持开发中。
