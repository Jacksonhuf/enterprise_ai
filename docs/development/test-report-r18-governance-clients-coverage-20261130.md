# R18 应用与 Agent 身份抽页及窄屏表格修复（2026-11-30）

## 缺口

R02 的 CAND-10 路由是 `/governance/access?tab=clients`，此前 R18 却借用 grants
抽页，没有应用身份页自己的宽/窄截图。同时，首次生成 390px 抽页时发现治理表被压到
逐字换行，列内容无法阅读，不能登记为视觉基线。

## 实现

- 新增 `governance-access-clients` 1280×720 抽页；
- 新增 `governance-access-clients-narrow` 390×844 抽页；
- R18 抽页由42扩展为44，并同步 manifest、Figma路线图、R02机器矩阵与R18文档；
- CAND-10 不再借用 grants 抽页，明确绑定自己的宽/窄证据；
- 治理表增加独立滚动容器，窄屏最小宽度720px，允许容器内横向滚动；
- 表格保留原生 table/thead/th scope 语义，不改为伪表格；
- 新增窄屏浏览器断言：治理表必须内部横向滚动，页面本身不得横向溢出。

## 视觉基线

共享表格修复影响以下窄屏治理页面。逐页确认后更新对应基线：

```text
governance-grants-narrow
governance-access-clients-narrow
governance-ops-exceptions-narrow
governance-audit-narrow
governance-usage-narrow
governance-ops-audit-narrow
```

没有提高 `max-diff-ratio` 来掩盖高度变化；更新后上述页面差异均为0%。

## 验证

```text
npm run test:cognara                 159/159 PASS
vue-tsc --noEmit                     PASS
npm run build                        3459 modules PASS
check:cognara-bundle                 PASS
真实 F/G + Chromium 44页门禁           PASS
validate-r18-spot-manifest-sync.py    44 spots PASS
validate-r02-r18-doc-sync.py          17 entries / 44 spots PASS
R18 pixel baseline                    44/44 PASS
```

截图：

- [应用与Agent身份 1280px](artifacts/r18-governance-access-clients-1280.png)
- [应用与Agent身份 390px](artifacts/r18-governance-access-clients-390.png)

44页测量记录见
[r18-pixel-measured-governance-clients-20261130.json](fixtures/r18-pixel-measured-governance-clients-20261130.json)。

## 验收边界

应用与 Agent 身份列表仍使用 demo 固定数据。本轮是真实 F/G 宿主 + Chromium + 测试
认知依赖，不是真实身份源、真实主体范围、Figma人工签收、MySQL多实例、读屏或生产
UAT。CAND-10、R18、R22 继续保持开放。
