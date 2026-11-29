# R15/R21 固定上游 bootstrap 完整性门禁（2026-11-30）

## 问题

`scripts/import-source.py` 在 `.source-revision` 存在时只检查三个哨兵路径便返回
“already available”。本轮实际出现哨兵齐全但
`backend/platform/third_party/anydoc-go` 缺失，导致 Go 测试在模块加载阶段失败。
这属于本地构建可靠性缺陷，不是上游源码或业务测试失败。

## 修复

- 固定上游完整性清单区分必需文件与必需目录；
- `anydoc-go/go.mod`、Session/Agent 来源、website-docs、cmd/server 和 DocReader
  client/proto 均纳入检查；
- 版本戳匹配但清单不完整时重新水合缺失文件，不再直接返回成功；
- 水合结束后再次检查完整清单，仍在缺失则输出相对路径并失败关闭；
- 新增完整/缺少 anydoc 两类离线单元回归，防止再次以部分目录伪装可用。

上游源码仍位于 `.gitignore` 覆盖的固定导入目录，不进入提交；产品覆盖文件由既有
`copy_missing` 语义保留。

## 验证

```text
scripts/import-source.py                    PASS
test_bootstrap_source_inventory.py          2/2 PASS
ontoexec full pytest                       729 collected, PASS

go test -tags=nomsgpack -run '^$' \
  ./internal/container ./internal/handler/session ./cmd/server
internal/container                          PASS 1.689s
internal/handler/session                    PASS 1.675s
cmd/server                                  PASS 1.681s
```

host compile 只证明固定来源可编译，不证明正式 Container 替换、Session/消息/路由
装配、生产配置、真实 SSO/MySQL 或联合 UAT 完成。
