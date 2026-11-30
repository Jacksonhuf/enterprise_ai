# R03 导航与迟到响应压力专项（2026-12-01）

## 范围

在真实 F/G Go 宿主和 Chromium 中增加两组确定性生命周期压力回归，继续使用
管理员演示身份和现有验证数据：

1. 审计列表请求保持挂起，立即离页到应用门户，再释放迟到响应；连续 5 轮。
2. 打开治理对象详情 Drawer，使用浏览器后退卸载页面，再前进重新进入；连续 6 轮。

该专项只验证本地前端生命周期与真实 Go HTTP 宿主组合，不替代真实 SSO、生产网络、
人工读屏、Figma 签收或生产 UAT。

## 断言

- 每次离页后释放审计响应，当前页面不得出现遗留 Drawer。
- 每次 Drawer 后退/前进后重新进入治理页，页面标题可见，Drawer 必须保持关闭。
- 完整 Chromium 门禁的 `pageerror`、组件错误和运行时错误集合必须为空。
- 压力场景不改变业务数据、不执行发布，也不触发授权变更。

机器报告见 [r03-lifecycle-stress-v1.json](fixtures/r03-lifecycle-stress-v1.json)。

## 结果

```text
late-audit-after-leave   5/5 PASS
drawer-back-forward      6/6 PASS
R03 stress scenarios    11/11 PASS
完整前端测试             159/159 PASS
browser 全门禁           PASS
pageerror                none
```

## 边界

本轮没有复现新的 `pageerror`，因此不能据此宣布 R03 根因全部确认。此前 RadioGroup
卸载测量问题保持已修复；本轮新增的是迟到审计响应和 Drawer 后退/前进的确定性回归。
其他 Drawer、慢网、真实身份、生产多实例和人工交互仍待独立验收，R03 保持开放。
