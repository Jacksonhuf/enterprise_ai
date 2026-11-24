# R14模型工具持久检查点第一切片

日期：2026-11-24（北京时间）；基线main@d1f09d5c1355f96138d46b179cf90f9a66747464（PR190）。

## 实现与验证范围

在复用的Engine/受控工具中接入RecordCall宿主端口，Go API调用服务/指标前保存可信
原请求身份。Session PendingToolTurn保存发布/Turn/消息与每个执行工具的幂等键、摘要、
资源、操作及状态，不保存工具原参数、HTTP凭据或原结果。模型用户原问题按会话数据保存。
成功提交消息时与审计/outbox事务一起清除检查点；不是新增永久推理日志或第二套Runtime。

STARTED先于网络，响应后RESPONSE_RECEIVED，异常为UNCERTAIN。收到响应不等于业务成功。
写检查点失败不发送；结果不确定后同运行后续工具停止派发。结果记录使用有界独立上下文，
不会因HTTP接收上下文取消抹掉已保存的原身份。正常服务缓存命中不追加第二个检查点。

模型轮次尚不支持自动续推理：错误或中断保留ActiveTurnID，普通recover受控409，
新聊天、重启和stop不会换键重跑。正常完成才提交消息并清除。浏览器输出隐藏内部检查点。

## 回归证据

- runtime三组专项含五个执行场景：先写再发送、服务缓存、记录前/后失败、网络丢失、指标执行。
  初版无记录逻辑时这些场景失败；接入后通过。网络取消后保存状态不复用已取消上下文。
- API模型协议夹具一次请求两个工具。第一个响应丢失时只派发一次；检查点UNCERTAIN持久化，
  JSON/SQLite存储重开后保持原键，新聊天/recover不执行工具或调用模型，普通主体隔离及凭据隐藏。
  Mock与实际Python D/E分别验证。正常两个工具各有STARTED后才发送，最后消息只提交一对。
- stop保留未知模型轮次；原单服务、真实SIGKILL与原模型成功路径继续回归。
- MySQL增量writer使用SQLite兼容SQL表检查真实raw_payload，新增/变更/清除模型字段且
  UpdatedAt固定。基线writer的三个新场景全失败，修复后通过；原四个场景保持。
- 真实MySQL schema5重开专项扩展模型检查点；本地无专用DSN，未执行，不以兼容SQL替代。

## 最终门禁

完整Go竞态命令：`COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost GOGC=50 GOMAXPROCS=4 go test -tags=nomsgpack -p 2 -race -count=1 ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications`

- 完整平台Go竞态：环境恢复后重新执行全部通过。runtime 3.101秒，API 38.314秒，applications 1.235秒；含真实D/E和SIGKILL回归。
- D/E：40+92+9=141项通过，另9个subtests，R02矩阵通过。
- git diff --check：通过。

本轮模型为OpenAI协议夹具，不能作为商业模型质量验收。真实MySQL/多实例、模型SIGKILL、
逐条工具lookup与续推理、同步D/E残留和生产UAT仍待验收。R14保持开发中。
远端CI以实际运行结果为准，不把runner未启动记为CI通过。


环境中断后本地改动完整保留，已在PR191首提交f4f97a6f191b53cb8ca35f52bd7e390290a93861
保存可审阅代码。上述完整回归针对该代码重新执行；本次最终追加仅更新验证/进度文档。
