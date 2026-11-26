# R13/R20/R21 对端HTTP请求期限开发测试报告

创建：2026-11-26；验证更新：2026-11-27（北京时间）。基线main@2e8130ed0f8c7441eb5855e5277120d96330a451（PR212）。

历史状态：2026-11-26执行环境unavailable，草稿的编译、gofmt和测试均NOT_RUN。2026-11-27环境恢复后续接PR213原head进行验证；实际命令和结果记录于下文，不沿用上一批通过结论。

## 任务与边界

依据剩余执行计划R13事件投递、R20依赖故障及R21运行治理。沿用G事件镜像/回执权威、公开HTTP协作和既有Go工程，不访问A—E数据表、不重放业务。只修改Go API的outbox_deliver.go、outbox_reconcile.go，新增专项测试与本记录；不改前端、DDL、依赖、身份协议或事件主体。

代码检查发现：outboxDeliverer通常使用http.DefaultClient，该客户端默认没有整体Timeout；现有备用10秒客户端仅在DefaultClient为nil时使用。后台flush直接继承运行context，不能保证单次网络请求有期限。公开/后台reconcile已有10秒聚合context，本次在probe原语增加相同上限以保护其他调用路径，不宣称既有reconcile路径一直无期限。

## 实现

两类请求在认证配置检查后各自创建context.WithTimeout(parent, 10*time.Second)，并在返回时取消子context。HTTP请求、响应及响应体读取沿用该context；调用方更短期限或取消继续优先。认证、event_id、幂等键、回执和失败处理不变，超时不作为成功回执。

这是单次HTTP期限，不是整个flush或队列排空时限；多条事件仍可能累计等待。标准net/http传输遵守context，不能据此承诺自定义不响应context的Transport被强制终止，也不构成生产SLO验收。

## 专项验证覆盖

新增3个顶层测试、8个子场景：

- 两类请求无调用方期限时必须携带至多10秒期限；有较早调用方期限时保持原期限；正常回执仍接受，返回时子context确实取消且不取消调用方。
- 两类请求传播调用方取消，结果不能为成功。
- 实际HTTP服务返回不完整回执并停顿，客户端响应体读取必须遵守调用方短期限，不能把半截回执当投递成功。

使用默认客户端替换的Transport测试明确串行执行，并通过cleanup恢复全局客户端。测试使用fixture服务凭据与自有loopback服务器，不需要真实秘密或业务数据库。

## 验证命令与顺序

1. gofmt并检查diff；先编译、执行新增专项：

```sh
cd backend/platform
go test -tags=nomsgpack -race -count=1 ./internal/platform/api \
  -run 'TestOutboxPeerRequests|TestOutboxPeerResponseBody'
```

2. 开启真实D/E的完整平台竞态门禁：

```sh
env -u ALL_PROXY -u all_proxy COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

3. 根目录make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1；核对同一head远端CI与审查，再决定完成合并。MySQL、生产容量及多实例仍需专用环境验收。

## 开发进度

本次续接PR213草稿，在原3项测试/8个子场景中补充子context释放断言；gofmt和首轮专项通过（API1.932秒），最终完整门禁结果见下文。本切片不关闭整个R13/R20/R21，20个未关闭一级任务口径不变。R09生产SSO等开放项不变；实际MySQL、生产容量和多实例仍需专用环境验收。保持既有Go F/G工程；与新导入Python主体设计的跨团队差异沿用既有登记，本批不迁移架构。


## 环境恢复后的首轮失败与处置

恢复后的环境继承ALL_PROXY/all_proxy的SOCKS配置，但Python未安装socksio可选
模块。httpx初始化代理时即ImportError，与实际目的地址是否loopback无关；仅设置
NO_PROXY不能避免此初始化。首轮check-de为5失败/193通过，未计通过；首轮Go真实
D/E联调出现同因ImportError并最终触发API包180秒超时，亦未计通过。

只在本地验证命令中用env -u ALL_PROXY -u all_proxy清除SOCKS变量，保留HTTP(S)
代理与NO_PROXY，不修改项目依赖/生产代理配置，不屏蔽失败测试。D/E复跑已得到
198+123+9=330项及9个subtests通过，R02矩阵/集成模式通过。最终Go结果见下文。

## 2026-11-27 最终验证结果

状态：本次请求期限切片的实现与本地回归完成。Go1.26.0：

```sh
cd backend/platform
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

全部通过：API115.983秒、runtime3.638秒、cognara-dev3.487秒，其余平台与命令包
通过。新增3项专项/8子场景及子context释放断言包含在最终完整回归中；真实Go/D/E、
SIGKILL和开发宿主测试启用。未将第一轮环境失败结果登记为通过。

根目录：

```sh
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

330项及9个subtests通过（198/123/9），含矩阵与集成模式；既有框架弃用警告不变。
gofmt与git diff --check通过。未提供专用MySQL DSN，不登记本轮真实MySQL通过。
执行计划、任务台账、接口和运维说明同步更新；R13/R20/R21整体仍部分交付，
20个未关闭一级任务口径不变。最终head远端CI/审查与合并结果记录于PR213，
不能以本地结果冒充远端CI或生产验收。
