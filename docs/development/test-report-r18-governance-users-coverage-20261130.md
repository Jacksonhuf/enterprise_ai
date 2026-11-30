# R18 企业用户抽页（2026-11-30）

## 缺口

CAND-08 路由为 `/governance/access?tab=users`，此前 R18 没有企业用户页独立证据，
`governance-access` 实际指向资源授权 grants。权限拒绝页不能替代用户列表本身。

## 实现

- 新增 `governance-access-users` 1280×720；
- 新增 `governance-access-users-narrow` 390×844；
- R18 抽页由48扩展到50；
- 同步 manifest、Figma路线图、R02 CAND-08、R18缺口清单和文档计数；
- forbidden 状态继续单独保留，不把拒绝页当作企业用户列表证据；
- 窄屏沿用可聚焦横向滚动表格，保留原生表格和操作语义。

## 验证

```text
npm run test:cognara                 159/159 PASS
真实 F/G + Chromium 50页门禁           PASS
validate-r18-spot-manifest-sync.py    50 spots PASS
validate-r02-r18-doc-sync.py          17 entries / 50 spots PASS
validate-r02-page-api-acceptance...   17 entries / 50 spots PASS
R18 pixel baseline                    50/50 PASS
```

新增两张基线差异均为0%。截图：

- [企业用户1280px](artifacts/r18-governance-access-users-1280.png)
- [企业用户390px](artifacts/r18-governance-access-users-390.png)

50页测量记录见
[r18-pixel-measured-governance-users-20261130.json](fixtures/r18-pixel-measured-governance-users-20261130.json)。

## 验收边界

用户列表仍为 demo 固定身份数据，不代表共享SSO、真实用户/组/角色、撤销、跨租户、
读屏人工验收或生产UAT。CAND-08、R09/R10、R18、R22保持开放。
