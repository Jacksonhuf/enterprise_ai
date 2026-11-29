# R02/R18人读台账与机器源同步（2026-11-29）

## 问题

机器矩阵已升级到17个F/G设计条目和41个R18抽页，但人读R02文档仍写38项，R18缺口清单
也把CAND-09/11/14错误标成“无专属抽页”。用旧文档汇报进度会产生错误结论。

## 当前事实

- 17个设计条目均有路由、源码视图和R18映射；
- manifest与Chromium spot均为41项；
- `governance-access-groups`、`governance-access-roles`和
  `services-engineer/services-narrow`均已存在；
- Figma字段核对17/17 matched；
- Figma最终人工签收、真实身份/A–E、MySQL、多实例与联合UAT仍未完成。

## 变更

- 新增 `r02-page-api-acceptance-matrix-v1.45.md`；
- 新增 `r18-gap-checklist-v1.45.md`，列出41个当前slug及真实开放项；
- 新增 `scripts/validate-r02-r18-doc-sync.py`；
- 将同步校验接入 `make check-de`。

校验要求：

- 人读矩阵抽页数与JSON/manifest一致；
- 17个设计ID全部出现；
- 41个slug全部能在R18清单找到；
- groups/roles/services专属项不能回退成借用壳层；
- 当前文档不得重新出现`38/38`或“services仅窄”旧标记。

## 验证

```text
OK: R02/R18 docs sync (17 design entries, 41 R18 spots)
OK: R02 matrix (17 design entries, 41 R18 slugs mapped)
OK: R18 manifest sync (41 spots)
```

## 边界

同步只修正台账和防漂移门禁，不把41个本地抽页等同于R18验收，也不改变Figma最终签收、
真实身份、A–E、MySQL、多实例、SLO或联合UAT状态。
