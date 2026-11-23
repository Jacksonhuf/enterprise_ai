# 测试报告 v1.132

## 增量

- `runbook-r22-triple-dryrun-signoff-path-joint-ledger-v1.132.json`
- `runbook-r22-triple-dryrun-signoff-path-rehearsal-gate-v1.132.json`
- 链 **V1132**（77 步）；**C77–C78**

## 本地验证

```bash
python3 scripts/validate-runbook-first-fill-rehearsal-table.py docs/development/fixtures/schema8-runbook-first-fill-rehearsal-table-v1.132.json
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.132.json
```