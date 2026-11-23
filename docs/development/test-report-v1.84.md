# 测试报告 v1.84 · R11-β / R12-γ / R02-β

日期：2026-11-23（UTC）

## 范围

- R11-β：出站 `cognitive.Client.Do` capture、`fg-de-contract-capture-ledger.md`、`validate-fg-de-contract-coverage.py`
- R12-γ：撤权、外租户证据、非法数量（F/G + D/E）
- R02-β：`r02-de-fg-api-matrix-v1.84.json`

## 本地执行

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run TestFGDE ./internal/platform/api
```

完整 v0.3 capture 校验仍在 CI：`validate-contract-capture.py` + 合并后的 `/tmp/cognara-contract.jsonl`。

## 结论

R11-β 与 R12-γ 主路径已登记；超时/退役与 R12-δ 仍开放。