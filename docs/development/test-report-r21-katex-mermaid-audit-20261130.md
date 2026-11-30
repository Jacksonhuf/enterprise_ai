# R21 KaTeX/Mermaid 生产依赖清零（2026-11-30）

## 初始风险

上一轮非破坏性依赖更新后，生产依赖审计仍剩：

```text
KaTeX: low  CWE-807，影响范围 >=0.11.0 <0.18.2
Mermaid: low，经 KaTeX 传递
```

npm 提示 `--force` 升级到 KaTeX 0.19.1 / Mermaid 12.4.0。进一步核对发现
`marked-katex-extension@5.1.13` 的 peer 范围是 `>=0.16 <0.19`，因此直接升到
KaTeX 0.19 会与现有 Markdown 集成不兼容。

## 升级方案

选择兼容且安全的最低可行版本：

```text
katex      ^0.16.45 -> ^0.18.2
mermaid    ^11.15.0 -> ^12.4.0
```

- KaTeX 0.18.2 已高于漏洞修复边界 0.18.2；
- Mermaid 12.4.0 声明 `katex:^0.18.0`；
- `marked-katex-extension` 保持 5.1.13，peer 范围覆盖 KaTeX 0.18；
- `npm ls` 确认直接依赖、Mermaid 和 Markdown 扩展去重到同一 KaTeX 0.18.2；
- Mermaid 12 要求 Node >=22.12，当前 Node 24.12.0 满足；
- 未使用 `--force` 或忽略 peer 依赖。

同时补齐 `playwright-core` 的 devDependency 声明。此前浏览器脚本直接导入该包，
但干净安装中未声明，可能依赖工作区残留模块而误通过。

## 审计结果

```text
npm audit --omit=dev  0 vulnerabilities
npm audit             0 vulnerabilities
```

生产、开发、可选和 peer 依赖当前均为 0 info/low/moderate/high/critical。

## 回归结果

```text
npm run test:cognara                                  159/159 PASS
Markdown/KaTeX/Mermaid targeted suite                  89/89 PASS
vue-tsc --noEmit -p tsconfig.cognara.json              PASS
npm run build                                          3459 modules PASS
check:cognara-bundle                                   267268/267268/809731 PASS
真实 F/G + Chromium 全门禁                              PASS
Chromium Mermaid flowchart / KaTeX formula runtime      PASS
R18 41 页像素基线                                      41/41 PASS
```

浏览器实际使用升级后的 Mermaid 12.4.0 渲染流程图，并检查 SVG 节点；使用 KaTeX
0.18.2 渲染公式并检查 `.katex` 输出。41 页像素测量见
[r18-pixel-measured-katex-mermaid-20261130.json](fixtures/r18-pixel-measured-katex-mermaid-20261130.json)。

## 验收边界

这是本地专项、真实 F/G Go 宿主 + Chromium、测试认知依赖和 demo 身份的验证。依赖
漏洞清零不等同于生产安全审计、真实商业模型、真实 A/B/C、MySQL 多实例、读屏或
联合 UAT 通过。
