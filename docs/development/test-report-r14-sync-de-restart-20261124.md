# R14同步D/E中断与重复派发防护

日期：2026-11-24（北京时间）；基线main@ded4838（PR192）。

## 实现

同步服务JSON日志使用进程内互斥与临时文件/fsync/replace写入；ASGI启动持有Linux独占锁。
同步请求及受理异步worker租约防止尚在执行的工作被另一个启动实例恢复。
RUNNING/旧无状态记录在启动时转INTERRUPTED；执行异常保留UNCERTAIN。原键重提409，
取消先授权后409，不发送协作式abort或新意图；可信完成缓存仍按原协议返回。
认领后复查完成缓存，补齐初次缓存读取与认领之间另一次执行已完成的竞争窗口。

## 测试

新增Python同步恢复专项15项参数展开测试，已纳入make check-de及GitHub validation。
- 子进程在原同步日志context持久化RUNNING后实际SIGKILL，重启HTTP facade后识别INTERRUPTED，
  lookup UNKNOWN、原键提交409、取消409，业务invoke未调用。
- 同主体及原资源绑定；跨用户404、撤权403，历史缓存CANCEL_ACCEPTED不能绕过中断拒绝。
- 可信完成缓存可复用且仍检查撤权；完成缓存竞争窗口不再调用业务。
- 运行/排空租约阻止第二实例恢复；已受理异步worker在关闭队列开关后仍持有同步日志租约。
- 两线程同键仅一个认领成功，另一执行ID不会丢失；异常结果保留，不再派发。
- 原子替换失败保留旧文件；损坏JSON、错误容器、非法行阻止启动并保留原字节。

新增Go真实HTTP集成：F/G发起原服务调用，D/E在测试延迟窗口保存RUNNING；
父测试对实际uvicorn子进程发送SIGKILL，原数据目录启动新D/E，验证INTERRUPTED、
Go recover不解锁、原键派发/cancel返回409，消息/用量保持0且不产生abort文件。
该场景在业务进入前注入退出，不声称覆盖已发生外部副作用后的业务补偿。

D/E门禁：40 + 107 + 9 = 156项顶层/参数展开测试通过，另9个subtests；R02矩阵通过。
完整平台Go竞态通过（COGNARA_REQUIRE_FG_DE_TESTS=1）：

```sh
go test -tags=nomsgpack -p 2 -race -count=1 ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

runtime 3.262s、API 51.238s、applications 1.296s，其他有测试包均通过。
包含新增真实D/E终止/重启、原有Go SIGKILL矩阵、模型检查点与逐条lookup回归。

## 未关闭项

该JSON日志仅单运行实例；多进程并发生产部署会拒绝启动，需要关系存储和多实例验收。
模型仍为协议夹具；真实模型续推理/模型硬退出、直接D执行日志、MySQL与多实例恢复仍未验收。
没有删除未知记录或自动恢复业务运行的管理入口。远端CI需核实最终head，不能以本地通过冒充。
