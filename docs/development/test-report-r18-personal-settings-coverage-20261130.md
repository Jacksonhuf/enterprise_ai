# R18 个人资料与通用偏好抽页（2026-11-30）

## 缺口

账户抽屉直接链接 `/settings/profile` 和 `/settings/general`，但此前 R18 只有企业、
模型和运维设置基线，没有登录用户个人设置的独立宽/窄证据。

## 实现

- 新增 `settings-profile` 1280×720 和 `settings-profile-narrow` 390×844；
- 新增 `settings-general` 1280×720 和 `settings-general-narrow` 390×844；
- R18 抽页由44扩展至48；
- 同步 manifest、Figma路线图、R02 SETTINGS-SECTIONS、R18缺口清单和文档计数；
- 分别设置2%/3%像素阈值，不继承其它页面更宽阈值。

页面仍区分“读取中、已同步、待保存、冲突、不可编辑”，不把空字段伪造成已保存值；
通用偏好保存后应用密度/时区，语言仍只保存偏好。

## 验证

```text
npm run test:cognara                 159/159 PASS
vue-tsc --noEmit                     PASS
npm run build                        3459 modules PASS
check:cognara-bundle                 PASS
真实 F/G + Chromium 48页门禁           PASS
validate-r18-spot-manifest-sync.py    48 spots PASS
validate-r02-r18-doc-sync.py          17 entries / 48 spots PASS
R18 pixel baseline                    48/48 PASS
```

新增四页像素差异均为0%。截图：

- [个人资料1280px](artifacts/r18-settings-profile-1280.png)
- [个人资料390px](artifacts/r18-settings-profile-390.png)
- [通用偏好1280px](artifacts/r18-settings-general-1280.png)
- [通用偏好390px](artifacts/r18-settings-general-390.png)

48页测量记录见
[r18-pixel-measured-personal-settings-20261130.json](fixtures/r18-pixel-measured-personal-settings-20261130.json)。

## 验收边界

页面使用 demo 身份和测试偏好存储；不是真实SSO、跨租户偏好、真实读屏、Figma人工
签收或生产UAT。R18/R22继续保持开放。
