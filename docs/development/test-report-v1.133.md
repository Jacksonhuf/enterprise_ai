# 测试报告 v1.133

## 增量

- `runbook-r22-signoff-dashboard-path-dryrun-recheck-ledger-v1.133.json`
- `runbook-r22-signoff-dashboard-path-dryrun-rehearsal-gate-v1.133.json`
- 链 **V1133**（79 步）；**C79–C80**

## 本地验证

```bash
python3 scripts/validate-runbook-first-fill-rehearsal-table.py docs/development/fixtures/schema8-runbook-first-fill-rehearsal-table-v1.133.json
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.133.json
```