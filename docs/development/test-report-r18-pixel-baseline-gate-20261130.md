# R18 像素基线门禁依赖与 41 页对比（2026-11-30）

## 发现

`scripts-verify-r18-baseline.mjs` 直接导入 `pngjs` 与 `pixelmatch`，但二者均未在
`package.json` 声明。干净安装或临时 worktree 无法运行像素门禁，会在导入阶段以
`ERR_MODULE_NOT_FOUND` 失败。

该缺陷此前被本地残留环境掩盖。本批将两者加入 `devDependencies`：

```text
pngjs       ^7.0.0
pixelmatch  ^7.2.0
```

它们只用于 PNG 解码和像素比较，不进入浏览器生产 bundle。

## 截图与对比

使用真实 F/G `cognara-dev`、WSL GCC、Chromium 和测试认知依赖生成 41 个 R18 抽页到
临时目录，未直接覆盖基线。首次对比：

- 40/41 页在各自阈值内；
- `apps-narrow` 差异 3.906%，原阈值 2.1%，是唯一失败页；
- 差异来源为已确认的“全部分类”范围控件增加高度和布局。

人工检查临时截图后，只更新 `r18-baselines/apps-narrow.png`。没有批量刷新其它基线，
也没有提高该页差异阈值。

## 最终结果

```text
npm run test:cognara-browser                     PASS
npm run verify:r18-baseline -- <capture-dir>     PASS
R18 spots                                        41/41 within limits
updated apps-narrow comparison                   0.000% diff
```

41 页测量记录见
[r18-pixel-measured-20261130.json](fixtures/r18-pixel-measured-20261130.json)。

## 验收边界

这是真实 F/G 宿主 + Chromium 的本地视觉回归。身份为 demo，认知依赖为测试配置；
不是 Figma API 同步、人工逐页像素签收、真实 SSO/A-B-C、MySQL 多实例、读屏验收或
生产 UAT。基线更新只证明当前实现与已提交本地基准一致，不关闭 R18/R22。
