# 测试报告 v1.131

## 增量

- `runbook-r22-triple-reg-signoff-dryrun-recheck-ledger-v1.131.json`（v1.130 三向登记与 v1.72 UAT dry-run 签收同窗复检）
- `runbook-r22-triple-reg-signoff-dryrun-rehearsal-gate-v1.131.json`（复检与 v1.130 三向门禁同窗）
- 链 **V1131**（75 步）；**C75–C76**

## 本地验证

```bash
python3 scripts/validate-runbook-r22-triple-reg-signoff-dryrun-recheck-ledger.py docs/development/fixtures/runbook-r22-triple-reg-signoff-dryrun-recheck-ledger-v1.131.json
python3 scripts/validate-runbook-r22-triple-reg-signoff-dryrun-rehearsal-gate.py docs/development/fixtures/runbook-r22-triple-reg-signoff-dryrun-rehearsal-gate-v1.131.json
python3 scripts/validate-runbook-first-fill-rehearsal-table.py docs/development/fixtures/schema8-runbook-first-fill-rehearsal-table-v1.131.json
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.131.json
python3 -c "import json; print(len(json.load(open('docs/development/fixtures/runbook-rehearsal-chain-orchestration-v1.131.json'))['steps']))"
```