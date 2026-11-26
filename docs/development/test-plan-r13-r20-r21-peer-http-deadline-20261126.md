# R13/R20/R21 对端HTTP请求期限开发记录（待验证）

日期：2026-11-26（北京时间）。基线main@2e8130ed0f8c7441eb5855e5277120d96330a451（PR212）。

状态：代码及测试已准备；编译、gofmt、专项、完整回归均NOT_RUN。当前执行环境明确标记unavailable，没有可用本地执行器；不得将本记录登记为PASSED或合并验收。

## 任务与边界

依据剩余执行计划R13事件投递、R20依赖故障及R21运行治理。沿用G事件镜像/回执权威、公开HTTP协作和既有Go工程，不访问A—E数据表、不重放业务。只修改Go API的outbox_deliver.go、outbox_reconcile.go，新增专项测试与本记录；不改前端、DDL、依赖、身份协议或事件主体。

代码检查发现：outboxDeliverer通常使用http.DefaultClient，该客户端默认没有整体Timeout；现有备用10秒客户端仅在DefaultClient为nil时使用。后台flush直接继承运行context，不能保证单次网络请求有期限。公开/后台reconcile已有10秒聚合context，本次在probe原语增加相同上限以保护其他调用路径，不宣称既有reconcile路径一直无期限。

## 已准备的改动

两类请求在认证配置检查后各自创建context.WithTimeout(parent, 10*time.Second)，并在返回时取消子context。HTTP请求、响应及响应体读取沿用该context；调用方更短期限或取消继续优先。认证、event_id、幂等键、回执和失败处理不变，超时不作为成功回执。

这是单次HTTP期限，不是整个flush或队列排空时限；多条事件仍可能累计等待。标准net/http传输遵守context，不能据此承诺自定义不响应context的Transport被强制终止，也不构成生产SLO验收。

## 测试已编写，尚未执行

新增3个顶层测试、8个子场景：

- 两类请求无调用方期限时必须携带至多10秒期限；有较早调用方期限时保持原期限；正常回执仍接受且子context清理不取消调用方。
- 两类请求传播调用方取消，结果不能为成功。
- 实际HTTP服务返回不完整回执并停顿，客户端响应体读取必须遵守调用方短期限，不能把半截回执当投递成功。

使用默认客户端替换的Transport测试明确串行执行，并通过cleanup恢复全局客户端。测试使用fixture服务凭据与自有loopback服务器，不需要真实秘密或业务数据库。

## 恢复执行后的验证顺序

1. gofmt并检查diff；先编译、执行新增专项：

```sh
cd backend/platform
go test -tags=nomsgpack -race -count=1 ./internal/platform/api \
  -run 'TestOutboxPeerRequests|TestOutboxPeerResponseBody'
```

2. 开启真实D/E的完整平台竞态门禁：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

3. 根目录make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1；核对同一head远端CI与审查，再决定完成合并。MySQL、生产容量及多实例仍需专用环境验收。

## 开发进度

本批为待验证草稿，不计已完成，不减少20个未关闭一级任务。PR212已合并；其测试结果属于上一批，不能作为本批代码通过证据。R13/R20/R21仍部分交付，R09生产SSO等开放项不变。环境恢复后应以草稿PR最新head继续，不从旧main重复开发。
