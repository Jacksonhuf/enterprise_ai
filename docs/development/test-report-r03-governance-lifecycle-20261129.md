# R03 治理页请求生命周期专项（2026-11-29）

## 问题

`Governance.vue` 已有授权、异常状态和审计跳转代次，但仍有以下离页竞态：

- 治理分页请求未绑定页面取消，卸载时也未主动失效；
- 运行状态/公共配置等静态请求可在离页后更新数据、错误和 loading；
- 应用目录请求只检查代次，没有取消页面 HTTP；
- 首次 `load()` 尚未结束即离页时，挂载流程仍可能继续加载应用目录。

## 实现

- 治理页增加页面级 `AbortController`。
- 分页治理请求绑定取消信号；组件卸载时调用 `collection.invalidate()`。
- 静态运营/配置请求增加 `RequestGeneration`，仅最新请求可提交数据或错误。
- 应用目录分页绑定页面取消信号，继续保留 `appsGeneration` 的旧响应隔离。
- 挂载流程仅在页面仍有效且为身份权限页时加载应用目录。
- 保留 `GrantMutation`、`ExceptionTransition` 和审计跳转原有失效/代次语义。

## 验证

| 检查 | 结果 |
|---|---|
| Chat、应用详情、编辑器、治理页 script setup 语法 | 全部通过 |
| `PagedCollection` 失效后忽略迟到下一页 | 通过 |
| 前端入口 import closure | 通过，51 个文件 |
| R18 manifest 身份门禁 | 通过，41 个抽页 |

## 未验证

- 当前无 `frontend/node_modules`，未运行完整 `test:cognara`、`vue-tsc`、Vite build。
- 当前无 Go 工具链和运行二进制，未执行真实浏览器 Tab 快速切换、授权/异常 Drawer、
  权限/审计/运营离页回归。
- TDesign 全量交互和 R18 Figma 视觉签收仍需 CI/浏览器证据；R03 不关闭。

## 结论

治理页已知请求脱离路径已修复，现有授权和异常业务状态机未被替换。R03 保持部分完成。
