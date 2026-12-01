# R18 本体工作台键盘与状态报告（2026-12-01）

## 完成内容

新增本体工作台对象列表 roving focus：

- `ArrowUp` / `ArrowDown` 在对象按钮间循环移动；
- `Home` / `End` 跳到首尾；
- 当前焦点元素失效时回到首项或末项；
- 列表提供可访问名称和键盘提示。

新增可见状态：

- 模型版本查询时显示“正在查找模型版本…”；
- 版本页读取时显示“正在读取本体版本…”；
- 空版本明确显示“当前版本没有可展示的对象”；
- 目录错误显示受控消息和明确“重试查询”动作；
- 版本错误继续显示受控消息与重试。
- 模型搜索、图谱、引用和版本对比组件均显示可见加载文本，而不只依赖
  `aria-busy`。

## 验证

```text
node --import tsx --test src/cognara/rovingFocus.test.ts
2 passed

npm run check:keyboard
OK: keyboard contract (24 Vue files)

npm run check:ui-states
OK: UI state contract (10 views + 4 ontology components + App shell, 139 anchors)

npx vue-tsc --noEmit -p tsconfig.cognara.json
PASS

npm run test:cognara
181 passed

npm run build
3486 modules PASS
```

## 边界

这是工程键盘、状态和构建门禁，不替代 Figma 逐页人工像素签收、人工读屏、
真实身份/A-B-C/MySQL 多实例或生产 UAT。R18 整体继续保持开发中。
