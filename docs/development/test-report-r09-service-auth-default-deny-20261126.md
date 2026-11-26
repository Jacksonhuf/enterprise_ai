# R09 服务认证缺配置默认拒绝测试报告

日期：2026-11-26（北京时间）。基线：main@297782e7f24a244ac2ba530f847a00bbea0e25e8（PR210）。

## 目标、边界与设计依据

依据R09配置缺失默认拒绝、执行计划批次4可提前准备，以及当前正式设计G1/CAP-032、
T-ARCH-06A—06C的默认拒绝/服务身份与用户委托分离原则。正式设计入口位于
modules/ontologymodel/docs/00_current_project_baseline_index.md。保持既有Go F/G
工程；其与新导入Python模块化主体设计的跨团队差异沿用既有登记，本批不迁移架构。

修复G内部入口在空服务令牌时可把空Bearer当作配置匹配，以及HMAC委托空密钥
仍可签发/验证的问题。数据写入权威仍是G Store；F通过既有认知客户端调用公开
D/E接口，不读取其他模块表。范围限backend/platform/的API、认知客户端、治理
签名模块、现有运行时测试及docs/development/；无前端、A/B/C、DDL或依赖变更。

## 实现与接口

- G内部路由及可信trace共用检查：服务令牌非空/非纯空白、恰好一个Authorization
  值、既有Bearer格式完全匹配。使用hmac.Equal比较。无效在存储/业务体解析前
  返回既有401错误；不信任调用方请求编号，不返回令牌或原始认证错误。
- Sign在空签名密钥时返回空串；Verify先拒绝空密钥。不是生成新的JWT/SSO协议。
  introspect保持200 active=false，authorization/check保持401。
- 认知客户端缺服务令牌或签名密钥，在序列化及HTTP前返回固定配置错误。镜像
  发送/回执探测缺服务令牌在HTTP前失败，已配置peer保留失败的deliverer，不能
  通过返回nil把远端发送当本地成功。
- 审计/用量接收继续只要求ServiceAuth，不要求用户委托密钥；原event_id、回执
  ACCEPTED/DUPLICATE和接收去重不变。其他业务授权/租户范围不变。

## 专项覆盖

新增8个顶层测试，含21个具名子场景；六类内部路由的拒绝矩阵另逐路由核对：

1. 六类内部路由在空/纯空白配置、无头、错误头、两种重复头顺序下均在存储访问前
   401；nil Store故意用于证明没有进入业务处理。
2. trace只信任有效单一服务认证，不沿用空配置、错误或重复头携带的请求编号。
3. 镜像投递/回执探测缺服务令牌零HTTP；配置peer时仍返回失败deliverer。
4. 独立构造原先可校验的空密钥HMAC，不借助改后的Sign生成攻击样本；空密钥不
   签发，也不接受该签名或正常令牌。
5. 认知客户端五种缺配置零HTTP、错误不泄露凭据/业务体；正常配置仍传递用户、
   Application、发布、Turn、用途和幂等键。
6. 实际HTTP入口五种无效服务认证401，无用量/回执写入且不信任外部请求编号。
7. 实际HTTP introspect拒绝空密钥伪造委托，authorization拒绝；同一服务令牌的
   用量事件仍可ACCEPTED后DUPLICATE且只入账一次。

最初7个专项通过（API2.017秒、governance1.013秒、client1.025秒）；随后补入
实际HTTP无效服务认证场景，随最终完整门禁验证。

## 回归与进度

首次完整回归暴露旧运行时夹具省略凭据，因新默认拒绝而提前退出。已在四个既有
测试文件的八处客户端配置显式fixture凭据，使原网络/取消/日志用例仍验证原目标；
未放宽生产检查。受影响runtime独立竞态回归通过（4.187秒）。

最终完整门禁及结果见下文记录。没有专用COGNARA_TEST_MYSQL_DSN，不登记本轮
真实MySQL通过。真实D/E是进程/HTTP集成证据，不代表商业模型或生产SSO验收。

R09由关键开发未闭环推进为部分实现；共享发行方、aud/租户/角色映射、真实登录/
组/角色、撤销和密钥轮换平台仍待。空密钥拒绝不构成生产密钥强度/轮换已验收。
R10/R15/R22及MySQL/多实例开放项不变，仍有20个一级任务未关闭；不按测试或PR
数量推算完成百分比。远端CI与评审按最终head另行核对并记录在PR。

## 最终门禁记录

仓库根目录：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198+123+9=330项及9个subtests通过；仅有既有框架弃用警告。

backend/platform，Go1.26.0：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

最终完整竞态回归全部通过：API121.092秒、runtime4.528秒、认知client1.034秒、
governance1.014秒，其余平台及命令包通过。新增8个顶层认证测试及21个具名子场景
已包含；实际Go/D/E联调开启，未将空令牌/空密钥检查改成测试专用分支。
gofmt检查与git diff --check通过。本轮无前端变更，不登记新的浏览器/视觉验收。
