# R14 停止身份、恢复状态与前端状态矩阵专项（2026-11-29）

## 依据与范围

- R14要求区分本地停止接收、远端受理、远端终态、不支持与不可达状态。
- 当前正式`CancelResponse`包含`cancel_request_id`、`target_id`和受控状态。
- 无活动执行时不得伪造取消成功；已有恢复日志不得因停止操作被丢弃。
- 本批修改F/G取消状态投影、停止接口响应、专项测试与浏览器状态矩阵。

## 实现

- F/G不再只投影远端`status`，同时保留通过长度校验的`cancel_request_id`和目标一致的
  `target_id`，分别返回为`remote_cancel_request_id`、`remote_cancel_target_id`。
- 远端目标与请求执行ID不一致时整体映射为`UNKNOWN`，不返回可能串用其他执行的关联ID。
- `turn_id`优先使用活动Turn；活动Turn缺失时从`PendingServiceTurn`或
  `PendingToolTurn`取得，避免恢复中的轮次失去关联。
- 无活动执行继续返回409 `REFERENCE_NOT_READY`，不发送远端取消，也不修改消息。
- 重复停止使用稳定的`stop_{assistant_message_id}`幂等键；恢复租约和待处理服务回执保持
  不变，不能因停止而解锁或盲重放有副作用请求。
- Chromium专项新增ACCEPTED、CANCELED、ALREADY_TERMINAL、UNREACHABLE和UNKNOWN
  UI矩阵，要求所有状态都显示恢复凭据提示且不生成assistant消息。

## 测试

已通过：

```text
npm run test:cognara
152 tests, 152 passed, 0 failed

node node_modules/vue-tsc/bin/vue-tsc.js -p tsconfig.cognara.json --noEmit
exit 0

node node_modules/vite/bin/vite.js build
3457 modules, build success

node --check frontend/scripts-r12-gamma-browser.mjs
exit 0

git diff --check
exit 0
```

Go专项已新增：

- 远端关联ID成功投影；
- 远端目标串用失败关闭；
- 无活动执行409且零消息副作用；
- 无活动Turn但有PendingToolTurn时返回恢复Turn并保留UNCERTAIN日志；
- 重复停止保持同一幂等键、恢复回执和业务消息不变；
- 远端不可达保留`recovery_required=true`。

## 未执行与边界

- 当前Windows宿主没有Go工具链；WSL也没有Go编译器，因此新增Go测试未在本机执行。
- GitHub Actions此前在job启动前失败，`runner_id=0`且无步骤，不能登记CI通过。
- 本地WSL可运行Linux后端，但没有Linux Chromium；Windows Chrome跨WSL执行因远程调试
  文件描述符不可用而失败。浏览器矩阵已编排，本机结果为NOT_RUN。
- 真实远端强制中止、Go Turn进程硬退出恢复、MySQL多实例原子取消和联合UAT仍未验收。
- R14保持开发中。
