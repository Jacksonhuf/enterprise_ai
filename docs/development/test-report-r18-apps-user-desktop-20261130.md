# R18 用户应用门户桌面抽页（2026-11-30）

## 缺口

Figma UI V1.1 节点 `4-2` 对应 `/apps` 的已授权应用门户。此前 R18 manifest 只有
`apps-narrow`，没有 1280×720 的用户桌面入口；现有 41 个抽页无法直接证明应用卡片、
搜索、分类范围、全部应用/最近使用和账户入口在桌面组合下成立。

## 实现

- 新增 `apps-user` 抽页：`/apps`、1280×720、`demo-user`；
- 抽页总数由 41 扩展为 42；
- 同步 `scripts-smoke.mjs`、底层 manifest、Figma 路线图、R02 机器矩阵和 R18 文档；
- 路线图门禁改为从 manifest 动态读取抽页数量，避免路线图使用另一份硬编码计数；
- 新增 `apps-user` 的 2% 像素阈值，不放开其它页面阈值。

## 截图与验证

使用真实 F/G `cognara-dev`、demo 身份和测试认知依赖，通过本机 Chromium 生成42页：

```text
npm run test:cognara-browser         PASS
npm run check:r18-figma-map          42 spot slugs PASS
validate-r18-spot-manifest-sync.py   42 spots PASS
validate-r02-r18-doc-sync.py         17 entries / 42 spots PASS
R18 pixel baseline                   42/42 PASS
apps-user pixel diff                 0.000%
```

截图：

- [用户应用门户 1280×720](artifacts/r18-apps-user-1280.png)

42 页测量记录见
[r18-pixel-measured-apps-user-20261130.json](fixtures/r18-pixel-measured-apps-user-20261130.json)。

## 验收边界

该证据是真实 F/G 宿主 + Chromium + demo 身份 + 测试认知依赖。不是 Figma API 同步、
人工逐页像素签收、真实 SSO、A/B/C、商业模型、MySQL 多实例、读屏或生产 UAT。
R18/R22 整项保持开放。
