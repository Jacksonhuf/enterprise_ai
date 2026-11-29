# R03/R18 治理 Tab 页面稳定性专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

`App.vue` 以 `route.fullPath` 作为 `router-view` key。治理页切换 Tab 时会修改
`?tab=...`，导致整个页面组件被销毁重建：

- 已加载状态被重复初始化。
- 当前 Tab 焦点丢失。
- 同一页面内切换被误当成新页面导航。

## 实现

- 新增 `routeViewKey`：
  - 忽略只影响页面内部视图的 `tab` query；
  - 保留 `request_id` 等页面身份 query；
  - 保留未知 query，避免未来深链语义被误吞；
  - 参数排序并安全编码，保证稳定 key。
- `App.vue` 的 `router-view` 和导航副作用改为使用该稳定 key。
- Governance 页面增加 `section` watcher；同一路径内切换 Tab 时：
  - 关闭旧授权/异常弹层；
  - 取消旧筛选防抖；
  - 重置旧分区筛选；
  - 加载新分区；
  - 切到身份与权限时按需加载应用目录。

## 验证

通过：

- 128 项前端与 TDesign 生命周期测试全部通过，其中新增 3 项 route key 测试。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3460 modules transformed。
- Bundle：startup/largest JS 258341 bytes，total JS 794860 bytes。
- 60 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 平台运营从“运行状态”切换“基础用量”后：
  - URL 变为 `?tab=usage`；
  - Tab ARIA ID 保持同一实例序列；
  - 焦点仍在选中的“基础用量”Tab；
  - 用量数据正常加载。
- 身份与权限从“企业用户”切换“用户组”后：
  - 正确加载用户组列表；
  - 选中 Tab 和焦点均为“用户组”；
  - Tab 面板名称为“用户组”。

## 限制

- 官方完整 browser smoke 仍需本地平台二进制和完整依赖环境；本轮使用真实运行页面
  验证路由、焦点和分区数据加载。
- Browser smoke 已加入同一实例 marker 与 Tab 焦点断言，完整环境恢复后应继续跑全量
  R18 抽页。

## 结论

`?tab=` 不再触发治理页整页重建，分区切换改为受控的同页数据更新；R03/R18 的快速
Tab 导航稳定性本轮完成专项闭环。整体 R18 逐页像素和人工签收仍保持开发中。
