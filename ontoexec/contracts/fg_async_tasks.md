# F/G 异步任务隔离增量契约

日期：2026-11-23。适用于 `DE_FG_ASYNC_TASKS=1` 的 fg_api 扩展接口；
不更改18项核心FGX接口的既有必填字段，不表示跨进程队列已达到生产要求。

## 身份与幂等

任务归属由内省后的 tenant_id、actor_user_id、application_id 组成，三者不能为空。
提交体内的用户/租户/owner不作为可信身份。任务ID绑定归属与完整Idempotency-Key；
服务执行ID也绑定相同可信主体与完整键，取消信号不再共用键前24字符构造的ID。
返回ID为不透明引用，调用方不得自行推导。
F/G服务执行在E内部传递相同可信命名空间用于D子任务ID，原request_id保留用于追踪；
异步任务隔离不能只停留在队列表，子执行缓存也必须按主体隔离。

持久记录新增 owner、request_digest、service_ref；这些字段不进入 public_task_view。
同主体同键同载荷返回原任务；同主体同键不同载荷409 IDEMPOTENCY_CONFLICT。
不同主体可以使用相同幂等键，产生不同任务和服务执行ID。

## 提交、轮询、取消与恢复

三个异步任务HTTP入口均先完成服务认证与委托认证，再校验1—128位
`[A-Za-z0-9_-]`的`X-Request-ID`；缺失或非法值返回INVALID_REQUEST，不读取任务、
不进入当前service.invoke判定、不创建任务且不写取消状态。请求ID仅用于追踪，
不能替代任务归属、授权或幂等键。
三个入口的DeError保持既有错误码和HTTP分类，响应统一为固定三字段
request_id/code/message/retryable；stage/detail不进入HTTP错误信封。未预期异常
返回固定安全INTERNAL_ERROR，不返回异常类型、堆栈或存储细节。

| 操作 | 当前校验 |
|---|---|
| POST /internal/v1/async-tasks | 认证、X-Request-ID、当前service.invoke、归属和请求摘要；重放也判权 |
| GET /internal/v1/async-tasks/{id} | 认证、X-Request-ID、归属完全匹配、当前service.invoke；之后才返回状态和结果 |
| POST /internal/v1/async-tasks/{id}/cancel | 认证、X-Request-ID、归属完全匹配、当前service.invoke；之后才允许状态/取消信号操作 |
| POST /internal/v1/execution-requests/lookup + async_task_id | 仅SERVICE_EXECUTION；先查归属及当前service.invoke，再读取该任务 |

异步任务扩展当前沿用service.invoke作为服务访问门禁，没有新增任意用户可授予的取消权限。
不存在、其他主体或缺少可信归属的任务统一404 ASSET_UNAVAILABLE。
本人的任务但当前服务授权撤销时403 AUTHORIZATION_DENIED，不返回结果或修改任务。

按async_task_id恢复时，只从该获权任务解析状态/结果，不与请求体中的另一幂等键缓存或
execution_id/service_execution_id提示合并；这些提示不能变成访问其他执行的凭据。

任务记录持久化为PENDING后，若worker租约获取或线程启动失败，进程内原子替换将该记录
转为FAILED，而不是留下永久PENDING。错误固定为INTERNAL_ERROR，
error.retryable=false，detail包含recovery_required=true、admission_failed=true及
safe_to_resubmit_same_key=false，不返回原始异常文本。此后同键同载荷返回该失败记录；
调用方保留原键并按恢复/人工核对流程处理，不自动重提业务。

RUNNING任务收到取消时，无论是否启用协作式中止，都先持久化取消意图：
CANCEL_RECEIVED表示意图已记录，但未声称执行已停止；启用且信号保存成功时才返回
CANCEL_ACCEPTED。按async_task_id恢复会带入任务已有的service_execution_id，
使IN_PROGRESS等查询可返回cancel_intent_recorded=true。该标注不改变任务状态，
也不构成重放授权。

意图或中止信号存储失败返回INTERNAL_ERROR及固定安全信息。意图失败时
detail.cancel_intent_recorded=false；中止信号失败时该字段为true且
downstream_abort_signaled=false，不能把已记录意图伪报为已中止。

## 旧记录与部署

旧任务缺少可信owner，不自动归属给首次读取者，轮询/取消/按任务ID恢复返回404。
提交命中旧算法生成的任务ID时409，阻止盲目重提旧业务；应先核对原执行状态，
由运维在受控流程中决定迁移或恢复。不能直接清空任务文件或随机换键重新执行。

本轮未承诺异步状态文件跨进程原子更新、进程崩溃续跑或通用取消保证；这些仍属R14。
