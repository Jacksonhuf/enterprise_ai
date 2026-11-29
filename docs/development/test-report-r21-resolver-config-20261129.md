# R21 C2/G1 resolver 配置 fail-fast 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复未知`DE_C2_MODE`/`DE_G1_MODE`静默回退Mock、http模式URL缺失时
隐式使用本机地址，并在启动期校验http模式URL。

依据：

- R21要求错误配置不能静默降级为Mock。
- R12真实下游模式必须显式可解释。
- URL不能向错误host或带userinfo地址发送服务请求。

## 2. 实现

- C2/G1 mode仅允许`mock`或`http`，忽略大小写与首尾空白。
- mock模式不读取/校验未使用URL，兼容旧配置。
- http模式URL必须显式配置，不再默认发送到`127.0.0.1:8041/8042`。
- http模式URL必须为HTTP(S)、含host，不允许userinfo、query或fragment。
- resolver新增统一`validate_config()`；fg_api与原生API启动期调用。
- 未知mode或非法URL在运行锁/worker/业务请求前拒绝。
- 错误不包含凭据或完整URL。

## 3. 验证

新增1个resolver配置unittest，覆盖C2/G1缺少URL时启动校验及直接调用适配器
工厂均立即拒绝；resolver配置unittest共5项，启动/resolver/适配器关联18项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_resolver_config tests.test_fg_startup_config tests.test_fg_http_adapters
```

完整非pytest回归：

```text
75个测试文件
280/280通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

摘要：`Ran 280 tests`、`OK`，三轮分别耗时29.415秒、28.839秒、28.761秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- URL语法不等同DNS、TLS、网络连通性或真实C2/G1 API验收。
- 本批只证明显式URL和启动失败语义；没有执行生产下游连接。
- mock仍保留给本地验证，不能作为生产下游通过证据。
- 真实C2/G1、TLS/代理、多实例和SLO仍未验收。
- R12/R21继续保持开发中或部分交付。
