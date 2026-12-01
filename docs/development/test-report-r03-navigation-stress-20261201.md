# R03 导航与迟到响应压力专项（2026-12-01）

## 范围

在真实 F/G Go 宿主和 Chromium 中增加两组确定性生命周期压力回归，继续使用
管理员演示身份和现有验证数据：

1. 审计列表请求保持挂起，立即离页到应用门户，再释放迟到响应；连续 5 轮。
2. 打开治理对象详情 Drawer，使用浏览器后退卸载页面，再前进重新进入；连续 6 轮。
3. 打开发布历史差异 Drawer，改变视口并通过浏览器后退回到应用概览；连续 5 轮。
4. 打开发布差异 Drawer，再打开“确认恢复为草稿”嵌套 Dialog，随后后退到概览；连续 5 轮。
5. 从个人资料进入通用偏好，修改时区后后退触发未保存提示，确认离开后前进重入；连续 5 轮。

压力场景在独立浏览器上下文中执行，避免前面数百次业务导航积累的历史栈影响后退目标。

该专项只验证本地前端生命周期与真实 Go HTTP 宿主组合，不替代真实 SSO、生产网络、
人工读屏、Figma 签收或生产 UAT。

## 断言

- 每次离页后释放审计响应，当前页面不得出现遗留 Drawer。
- 每次 Drawer 后退/前进后重新进入治理页，页面标题可见，Drawer 必须保持关闭。
- 发布历史差异 Drawer 在当前 Tab 地址被移除时必须关闭，不能遮挡概览。
- 嵌套恢复 Dialog 必须随发布 Drawer 所属 Tab 上下文一起关闭。
- 设置未保存 Dialog 完成离开后不得残留，前进重入应显示目标分区且无旧请求错误。
- 完整 Chromium 门禁的 `pageerror`、组件错误和运行时错误集合必须为空。
- 压力场景不改变业务数据、不执行发布，也不触发授权变更。

机器报告见 [r03-lifecycle-stress-v1.json](fixtures/r03-lifecycle-stress-v1.json)。

## 复现与根因

第 3 组首次执行时稳定复现：发布历史差异 Drawer 打开后，浏览器后退将地址从
`?tab=releases` 切回概览，但 Drawer 仍保持 `t-drawer--open`，持续遮挡新页面。

根因是 `ApplicationDetail.vue` 的 `route.query.tab` 监听只更新当前 Tab，没有清除
所选发布记录。Drawer 可见性直接依赖 `selected`，因此路由上下文变化后仍保留旧对象。

清除 `selected` 后，第 4 组继续复现了第二层残留：恢复 Dialog 的可见性由独立的
`ReleaseRestore.visible` 管理；Tab 变化没有关闭该状态机，因此跳过 Drawer 后仍可留下
嵌套 Dialog。

修复：

- 路由 Tab 实际变化时清除 `selected`；
- 路由 Tab 实际变化时关闭 `ReleaseRestore` 的 Dialog；
- 页面内主动切换 Tab 时同时清除 `selected` 并关闭恢复 Dialog；
- 既有 `selected` 监听继续把比较目标重置为当前草稿。

## 结果

```text
late-audit-after-leave   5/5 PASS
drawer-back-forward      6/6 PASS
release-drawer-back-to-overview 5/5 PASS
restore-dialog-back-to-overview 5/5 PASS
unsaved-settings-back-forward 5/5 PASS
R03 stress scenarios    26/26 PASS
完整前端测试             159/159 PASS
类型检查 / 生产构建      PASS
browser 全门禁           PASS
pageerror                none
```

## 边界

本轮修复了发布 Drawer 与嵌套恢复 Dialog 的路由上下文残留，但没有产生新的
`pageerror`，因此不能据此宣布 R03 全部根因已确认。此前 RadioGroup 卸载测量问题保持
已修复。其他 Drawer、慢网、真实身份、生产多实例和人工交互仍待独立验收，R03 保持开放。

## 新增授权抽屉后退与前进

从「企业用户」切到「资源授权」，打开新增授权抽屉后按浏览器后退。
修复前，URL 和选中 Tab 已回到企业用户，抽屉仍然可见。
修复后，分区变化会关闭新增授权抽屉。浏览器前进回到资源授权时，抽屉保持关闭。
回归覆盖普通表单和审阅状态，3 轮通过。包含原有场景的生命周期测试共 29 轮通过。
本次使用隔离的依赖安装目录，省略了因 CDN 受限而无法下载的 SheetJS。
当前 Cognara 构建不引用该包。仓库依赖声明和锁文件无改动。

## 撤销授权提交期间切换分区

确认撤销后暂扣 HTTP 响应，浏览器后退到「企业用户」时立即关闭撤销弹层。
释放无法确认成功的响应后，返回「资源授权」显示重新加载提示。重新加载前不能发起新的
授权操作，整个过程只有一次撤销请求。浏览器专项通过，完整生命周期矩阵 30 轮通过，
前端测试 160 项通过。
