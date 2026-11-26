# R09 演示浏览器身份显式启用测试报告

日期：2026-11-26（北京时间）。基线main@dd64059361895d4726ef1b3717461ea4064ee5fd（PR211）。

## 任务与设计边界

依据R09“验证身份只能显式demo启用”、执行计划批次4及G1/CAP-032默认拒绝原则。
正式设计入口为modules/ontologymodel/docs/00_current_project_baseline_index.md，
模块归属为G身份准入/F应用使用。数据权威仍是既有G/F Store，跨模块只沿公开
D/E契约。本批不修改专业模块、前端、存储模型、DDL、依赖或业务授权范围。

问题：cognara-dev已有--demo进程级保护，但api.Server的浏览器认证无条件调用
DemoIdentity，嵌入其他宿主时默认行为不安全。修复须位于Server，不只在启动脚本。
沿用既有Go F/G工程；与新导入Python主体设计的跨团队架构差异继续保持已登记，
不自行迁移。共享身份提供方方案尚未冻结，本批不自建生产JWT/SSO。

## 实现

Server新增AllowDemoIdentities，零值false。所有受保护浏览器路由默认401，在
存储或业务体解析前拒绝。已有服务令牌/签名密钥、请求头和业务体均不能打开此
宿主字段；公开健康/就绪与内部ServiceAuth沿用独立职责。

显式打开后只接受单个既有Bearer演示凭据，拒绝裸demo字符串、其他认证方案和
重复Authorization值，保留原角色、租户和资源权限。cognara-dev先通过--demo
检查，再将该值显式传入Server；20个测试文件33处浏览器夹具明确打开，服务接收
专用peer继续使用默认关闭。装配依赖隐式demo的其他验证宿主必须显式调整。

无新增身份API、响应Schema、环境开关或第二套Runtime。选项不能用作生产登录
方案；正式身份适配器和R10/R15集成另行交付。

## 专项覆盖

新增4项API顶层专项、17个具名子场景：

- 默认关闭：四类演示账户、八类读取/写入/聊天/恢复/治理路由均401。刻意不配置
  Store，证明拒绝发生在存储或业务体处理前；配置服务密钥也不隐式启用。
- 显式开启：缺头、裸账户、Basic、错误大小写、空Bearer、未知身份，以及重复头
  有效在前/在后/相同值，九种情况拒绝。
- 实际HTTP验证四类主体角色/租户绑定；普通用户无构建权、工程师可构建、外租户
  看不到应用。开启demo没有额外权限。
- 关闭demo的实际HTTP宿主拒绝浏览器读取/写入，但合法服务事件仍ACCEPTED，
  验证用户身份与服务身份分离。

API专项竞态通过（1.837秒）。另新增两个实际开发宿主子进程测试：
无--demo时非零退出且不创建数据目录；--demo时真正启动loopback宿主并通过账户
接口验证演示登录可用。测试仅启动/清理自身Go子进程和临时目录，不启动专业组件。
子进程helper仅在测试显式环境中运行，不为生产入口增加故障注入。

## 进度与验收边界

R09本次“演示身份只能显式启用”切片完成，整项仍部分实现。企业SSO/JWT发行方、
audience/租户/角色映射、真实撤销/轮换、正式宿主和联合UAT仍待；R10/R15/R22
不关闭，一级未关闭任务仍为20项。不按测试数/PR数推算产品完成百分比。
没有专用MySQL测试DSN，不登记本轮真实MySQL通过；共享SQLite/JSON或真实D/E
进程不替代生产MySQL/SSO验收。无前端变更，不登记新的视觉/浏览器验收。
最终门禁结果在下文记录；远端CI和审查按最终head记录于PR。

## 最终门禁记录

仓库根目录：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198+123+9=330项及9个subtests通过，含R02矩阵和集成模式；仅有既有弃用警告。

backend/platform，Go1.26.0：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整竞态回归全部通过：API124.589秒、runtime4.339秒、cognara-dev4.115秒，
其余平台及命令包通过。真实Go/D/E和SIGKILL恢复回归启用，两个新增开发宿主
进程场景已执行；helper在普通测试进程中按设计跳过。gofmt及git diff --check通过。
