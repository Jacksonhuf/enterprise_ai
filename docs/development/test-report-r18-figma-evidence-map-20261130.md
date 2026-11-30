# R18 Figma 节点与证据映射门禁（2026-11-30）

## 目标

此前 `r18-figma-route-map.json` 已把 Figma 节点映射到路由、角色、视口、状态和代码
文件，但专项状态与新截图只存在于报告正文。报告移动、截图删除或状态名称漂移时，
机器门禁仍可能通过。

本批增加“Frame → state → evidence level → report → artifacts”的可校验证据映射。
它只改善 R02/R18 证据一致性，不改变页面业务能力，也不把本地专项升级为 Figma
人工签收、真实组件或生产验收。

## 覆盖状态

| Figma 节点 | 新增状态 | 证据级别 |
|---|---|---|
| `4-2` 应用 | `category-scope-pending`、`narrow` | `LOCAL_CHROMIUM_FIXTURE` |
| `35-3354` 账户与租户 | `account-switch-unavailable`、`account-panel-stacked`、`account-focus-loop`、`narrow` | `LOCAL_CHROMIUM_FIXTURE` |

证据映射分别指向分类范围专项和账户专项报告，以及对应的 1280px/390px PNG。

## 门禁

`scripts-check-r18-figma-map.mjs` 现在校验：

- Frame node-id 唯一，角色、视口、状态和代码数组有效；
- 每个证据组引用已知 Frame，状态必须在 Frame 的 `states` 中声明且不重复；
- 证据级别只允许 `LOCAL_STATIC`、`LOCAL_UNIT`、`LOCAL_CHROMIUM_FIXTURE`、
  `REAL_COMPONENT`、`PRODUCTION_UAT`；
- 报告和每个截图必须真实存在且为文件；
- 报告必须直接引用证据截图文件名；
- 报告和截图解析后的路径不得越出仓库；
- 原 9 个未绑定路由、3 个绑定节点和41个抽页的约束保持不变。

## 验证

```text
npm run check:r18-figma-map PASS
 3 bound nodes, 2 evidence sets, 9 explicit unbound routes, 41 spot slugs

npm run test:cognara       159/159 PASS
node --check               PASS
git diff --check           PASS
```

## 验收边界

证据级别明确为本地 Chromium + 最小 HTTP 夹具。当前没有 `REAL_COMPONENT` 或
`PRODUCTION_UAT` 证据，`coverage.design_signoff` 仍为 `OPEN`。本批不替代 Figma
人工像素签收、真实 SSO、A/B/C、MySQL、读屏或联合 UAT。
