# R03 应用详情页请求生命周期专项（2026-11-29）

## 问题

`ApplicationDetail.vue` 在进入页面后并行请求应用详情、发布历史、模型目录、资产目录
和运行状态。路由离开后，这些请求仍可能提交结果；多次重载时，较早的发布历史
`reset` 也可能先完成并在新详情请求尚未完成时显示旧数据。

## 实现

- `PagedCollection` 增加 `invalidate()`，使当前分页代次失效并释放 loading。
- 应用详情页增加页面级 `AbortController`。
- 应用详情、发布历史、模型、资产和运行状态分别使用请求代次。
- 每次新详情读取先失效旧发布历史，再加载新详情。
- 组件卸载时：
  - 中止所有页面 HTTP 读取；
  - 失效应用详情、模型、资产、运行状态请求；
  - 失效发布历史分页；
  - 失效恢复草稿状态机。
- 发布历史重试在页面已卸载时直接返回。

## 验证

| 检查 | 结果 |
|---|---|
| `ApplicationDetail.vue` script setup TypeScript 语法 | 通过 |
| `PagedCollection` 失效后忽略迟到下一页 | 通过 |
| 前端入口 import closure | 通过，51 个文件 |

本地使用 Node 24 TypeScript transform 对独立逻辑进行验证；CI 的 `test:cognara`
使用 `tsx` 运行更新后的 `pagedCollection.test.ts`。

## 未验证

- 当前无 `frontend/node_modules`，未运行完整 `test:cognara`、Vue 类型检查和构建。
- 当前无 Go 工具链和运行二进制，未执行真实浏览器详情页快速重载/离页回归。
- Editor、Governance 与其他 Drawer 的异步路径仍需继续审计，R03 不关闭。

## 结论

应用详情页请求脱离和旧历史回填风险已修复并纳入纯逻辑回归；R03 继续保持部分完成。
