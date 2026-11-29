# R21 前端生产依赖审计与 UI 回归（2026-11-30）

## 初始风险

使用 Node.js 24.12.0 / npm 11.6.2 对锁文件执行
`npm audit --omit=dev --json`，初始生产依赖共有 19 项：

- high 14；
- moderate 3；
- low 2；
- critical 0。

直接风险包含 axios、Vue、vue-i18n、DOMPurify 与 Mermaid，另有 fast-uri、
follow-redirects、nanoid、postcss、source-map-js、browserslist 等传递依赖。

## 修复

执行非破坏性的 `npm audit fix`，不修改 semver 范围、不执行 `--force`。锁文件更新
40 个包，主要包括：

```text
axios                 1.16.0 -> 1.21.1
vue                   3.5.34 -> 3.5.46
vue-i18n              11.4.2 -> 11.4.24
dompurify             3.4.11 -> 3.5.0
mermaid               11.15.0 -> 11.17.2
mermaid parser         1.1.1 -> 1.2.1
postcss               8.5.14 -> 8.5.34
fast-uri               3.1.3 -> 3.1.9
follow-redirects      1.16.0 -> 1.16.3
```

修复后生产审计为 2 low、0 high、0 critical。剩余项为 KaTeX 0.16 的原型污染前置
风险及其 Mermaid 依赖；官方修复要求 KaTeX 0.19.1 / Mermaid 12 major，未自动升级。

## UI 回归

```text
npm run test:cognara                 155/155 PASS
vue-tsc --noEmit                     PASS
npm run build                        3458 modules PASS
bundle startup/largest/total          265887/265887/808068 bytes PASS
R18 Figma route map                   3 bound nodes, 41 spot slugs PASS
accessibility / UI states / keyboard / feedback / announcement PASS
```

前端导入闭包 62 个文件，视觉基础 34 个锚点，UI 状态覆盖 9 个 view + App shell、
121 个锚点。当前用户未跟踪的前端组件/资源参与了只读门禁，但未修改或提交。

## 边界

本轮只覆盖本地依赖锁、静态/单元、类型检查和生产构建；不替代 Figma 逐页人工像素
签收、真实身份/A-B-C/MySQL、真实 Chromium 生产流程、读屏人工验收或联合 UAT。
