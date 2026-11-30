# R18 窄屏治理表键盘滚动（2026-11-30）

## 问题

应用与 Agent 身份窄屏页面已通过容器内横向滚动解决表格逐字挤压，但滚动容器仅能被
鼠标或触控操作。浏览器不保证聚焦普通 overflow 容器后，方向键一定改变容器滚动位置。

## 实现

- 治理表滚动容器增加 `role="region"`、`tabindex="0"` 和动态可访问名称；
- ArrowRight / ArrowLeft 按容器宽度滚动一页约70%，并限制在有效范围内；
- Home / End 分别移动到表格横向起点和终点；
- 仅在存在横向溢出时拦截按键，不改变普通页面方向键行为；
- 保留原生 table、thead、th scope、单元格和操作按钮语义。

## 验证

```text
npm run test:cognara          159/159 PASS
vue-tsc --noEmit              PASS
npm run build                 3459 modules PASS
check:cognara-bundle          PASS
真实 F/G + Chromium 44页门禁    PASS
```

浏览器门禁对每个窄屏治理表验证：

- `role=region` 与 `tabindex=0`；
- 容器确实存在内部横向溢出；
- 页面文档本身没有横向溢出；
- 聚焦容器后 ArrowRight 使 `scrollLeft > 0`。

本批不改变布局，不更新像素基线。

## 验收边界

这是真实 F/G Go 宿主 + Chromium + demo 身份 + 测试认知依赖的本地键盘回归。未执行
真实读屏软件、触屏设备、真实身份源、A/B/C、MySQL 多实例或生产UAT。
