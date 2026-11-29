# R21 启动关键配置 fail-fast 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收紧fg_api启动配置，确保安全关键参数在创建目录、获取运行锁或启动worker前完成
校验。

依据：

- R21要求配置校验和失败关闭。
- F/G服务令牌与回调URL直接影响身份和事件投递安全。
- 非预期模式不能静默解释为rules/关闭。

## 2. 实现

- COGNARA_SERVICE_TOKEN必须非空且无首尾空白。
- DE_FG_URL必须为http/https、含host，不允许userinfo、query或fragment。
- DE_FG_DOWNSTREAM仅允许rules/integrated。
- DE_FG_ASYNC_TASKS仅允许空值或常见布尔字符串。
- DE_FG_ASYNC_ABORT使用同一布尔解析规则，未知值不再静默解释为false。
- DE_STARTUP_BOOTSTRAP也使用同一规则，非法值不会静默降级为不初始化。
- 原生API的DE_ADMIN/DE_DEV在startup校验非法值；请求路径遇到非法值仍默认拒绝。
- 校验发生在数据目录创建、schema检查、运行锁和worker启动前。
- 错误信息固定，不包含token或完整URL。

## 3. 验证

新增3个startup-config unittest，启动配置/schema初始化关联8项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_startup_config tests.test_fg_explicit_startup_init
```

完整非pytest回归：

```text
74个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- URL语法校验不验证DNS、TLS、连通性或生产代理。
- 不等同SSO/JWT issuer、audience、撤销或密钥轮换配置。
- 真实部署Secret Manager、配置热更新和多实例一致性仍未验收。
- R09/R21继续保持部分实现或部分交付。

## 5. 后续布尔开关统一复核

后续切片将异步任务与中止开关的运行期解析统一到共享`boolean_env`。启动期同时校验
五个开关，非法值在目录、锁和worker前失败。启动、管理、健康、异步配置16项通过。

当前完整非pytest基线：

```text
93个测试文件
378/378通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮墙钟分别为47.251秒、45.425秒、44.257秒。五项契约/元数据门禁、R21告警及
六指标联动门禁、`compileall`、`pip check`与`git diff --check`通过；266个改动/
未跟踪文件秘密模式扫描0命中。
