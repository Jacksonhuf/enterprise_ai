# R18 折叠与窄屏导航专项（2026-11-29）

## 设计依据

Figma UI V1.1 的共享壳层采用清楚的“应用—认知资产—构建—治理”导航层级，账户入口
固定在左下。窄屏可压缩空间，但导航名称、当前页面和权限范围不能随之丢失。

原型入口：

`https://www.figma.com/proto/ozzfbjVDKYn7Tsdw9mtbqX/%E4%BC%81%E4%B8%9A%E8%AE%A4%E7%9F%A5%E5%B9%B3%E5%8F%B0-%C2%B7-UI-V1.1-%C2%B7-%E9%9B%BE%E7%81%B0%E4%B8%8E%E9%9D%99%E8%93%9D?node-id=4-2&page-id=2%3A63&starting-point-node-id=4%3A2`

本轮只读取原型，不修改 Figma。

## 修复问题

1. 折叠及 640px 以下导航原来只向辅助技术暴露“应、资、服、构、管”单字，虽然
   鼠标悬停时有 `title`，但读屏名称仍不完整。
2. 紧凑导航只依赖 `/governance/operations` 的 RouterLink 活动类；进入身份、审计或
   其他治理路由后，用户看不到当前治理入口。
3. 640px 以下布局强制显示紧凑导航，但折叠按钮仍然可见且可聚焦；点击后不会改变
   导航形态，形成无效操作。
4. 紧凑导航缺少独立滚动区域，极低高度窗口下可能挤压左下账户入口。

## 实现

- 新增 `compactNavigation.ts`，按构建和治理权限生成紧凑导航项。
- 每一项提供完整 `aria-label` 和 `title`；可见单字标记设为 `aria-hidden`。
- 应用、构建和治理支持嵌套路由当前项；使用严格的路径段匹配，`/assets-archive`
  不会被误判为 `/assets`。
- 当前项同时写入 `aria-current="page"`，并以浅蓝底、边框和左侧静蓝标记强化反馈。
- 紧凑导航增加独立滚动区和固定触控目标尺寸。
- 640px 以下隐藏无意义的折叠按钮，品牌区居中，保留 64px 紧凑导航宽度。
- 设计、A11Y 和 UI 状态门禁增加对应结构检查，并新增 4 项权限、嵌套路径和
  治理跨分区测试。
- 使用无外部服务依赖的临时本地 API 夹具完成生产构建浏览器验证；夹具不进入产品
  运行路径，也不作为真实身份或业务数据证据。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，140 tests / 0 failed |
| 路由与导航测试 | 4 项通过 |
| 前端入口闭包 | 通过，66 文件 |
| 视觉基础门禁 | 通过，28 anchors |
| A11Y 门禁 | 通过，20 个 Cognara 入口闭包文件 |
| UI 状态门禁 | 通过，9 views + App shell / 52 anchors |
| 键盘门禁 | 通过，19 个 Cognara 入口闭包 Vue 文件 |
| 动作反馈门禁 | 通过，21 anchors |
| Cognara `vue-tsc` | 通过 |
| Vite 生产构建 | 通过，3466 modules |
| Bundle | startup/largest JS 260328 bytes；total JS 800152 bytes |

真实 Chromium 对本地生产构建和固定夹具的验证结果：

- 1280px 展开态显示完整主导航；折叠后显示完整可访问名称的紧凑导航。
- `/apps` 时“应用”具有 `aria-current=page`，侧栏宽度为 64px。
- 390×844 时折叠按钮不可见，“治理”入口可见且具有 `aria-current=page`。
- `/governance/access?tab=users`、`/governance/audit` 和
  `/governance/operations` 均保持治理入口为当前项。
- 页面标题、主内容焦点和现有账户按钮未回归。
- 使用真实本地 Go 服务再次验证 390×844：治理入口 `aria-current=page`，侧栏 64px；
  业务用户真实会话与管理员治理页均正常加载。

## 边界

本轮只消费固定验证数据，不证明真实身份、真实企业切换、生产模型或后端全链通过。
Figma 仍是设计对照源而非 API 自动同步。R18 的逐页像素和人工视觉签收继续保持开发中。
