# Publish the local cross-business pilot

This procedure targets the local F/G demo host for tenant `42`, scope `east`,
and `demo-user`. The dedicated T04 graph application remains available separately.
Run only against the loopback demo instance and serialize publication runs.

Business labels guide the model and the assets selected for a release; they do
not substitute for query tools. Replenishment applications can read authorized
order facts independently of their calculation service. For this fixture, set
`DE_C2_MODE=http` and `DE_C2_URL` to the trusted local ABC base; a passing A4
context check alone does not prove that D/E is using the live C2 adapter.

```sh
python deployment/local/publish_cross_business.py --fg-url http://127.0.0.1:8080 prepare
```

The server generates the application ID. A repeat call returns the same ID if
there is exactly one matching app; keep it for all downstream configuration.

Coordinate A/B/C binding before release:

- For relational execution, have the C2 maintainer approve that ID in the exact
  local tuple scope. Keep the reviewed tuple, subject, object and user limits;
  do not grant a wildcard or change the tenant. Probe successful reads of the
  approved fields and verify out-of-scope queries remain denied for the pilot.
- For graph execution, keep `C1_LOCAL_PUBLISHED_APP_ID` set to the dedicated app
  and set `C1_LOCAL_PILOT_APP_ID` to the new app ID on the same `test` instance.
  Probe exact A4 context and the C1 OUT/IN slice as `demo-user`; verify that a
  different user or unlisted app cannot read the fixture. Omit this binding if
  the pilot will not expose graph execution.
- Confirm scoped A4 discovery and context for the order integration asset before
  enabling its tools. Confirm the deployed `replenishment-gap@v1.1` reference
  and a successful scoped invocation before enabling the service. When a probe
  does not pass, leave that capability disabled.

Record the reviewed preflight results in a local JSON file. This is an operator
attestation, not an automatic receipt verifier: `evidence_ref` must identify a
real scoped probe or receipt from the target local stack. Use just the entries
that passed; `relational` requires `context`.

| `checks` key | Exact `target` | Enabling effect |
|---|---|---|
| `context` | `7877fb757aed4d6dadbe9abf149e5329` | Discover and read context |
| `relational` | `7877fb757aed4d6dadbe9abf149e5329` | Execute relational queries |
| `graph` | `f5406c9bee6d430992be8ec0c8c88972` | Execute the bounded C1 graph query |
| `service` | `replenishment-gap@v1.1` | Call the published service |

Example shape (replace all placeholders with observed values):

```json
{
  "app_id": "<generated app ID>",
  "tenant_id": "42",
  "user_id": "demo-user",
  "scope": "east",
  "checks": {
    "context": {
      "target": "7877fb757aed4d6dadbe9abf149e5329",
      "status": "PASS",
      "evidence_ref": "<reviewed probe reference>"
    }
  }
}
```

```sh
python deployment/local/publish_cross_business.py --fg-url http://127.0.0.1:8080 publish \
  --app-id <generated-id> --model-id local-agent-449 --validation <local-json-file>
```

The script runs the F/G release check with draft revision protection. It grants
`application.use` only after the checked release is published. Repeat with the
same configuration after a partial run; a different active configuration
requires a reviewed migration. Retain the exact grant IDs printed during the run.
Smoke-test the release in fresh sessions and check that the dedicated graph app
still works. On rollback, revoke the reported grants by their exact IDs using
F/G governance, remove only the pilot ID from the local bindings, and check its
absence in the user app list. Preserve the dedicated graph app and audit records.

The local pilot `app_58321ea49e04ecc0129902e3` verified exact-name discovery,
asset context, SO1002 status via C2 (`exe_27533f8300e745c181508f49191a9681`),
and the BL-02 alternatives via C1/Neo4j (`exe_89e3dbe07344407bab02dd701e30f90c`).
Release `release_9f214ad3421434ce1b285edd` also verified the replenishment
service at target 350 (`exe_c680b17bb2b44563a928280549f65b3c`). These are
explicitly authorized test slices, not a full production catalog.

The active C2 revision 7 adds the order creation timestamp, customer edge and
customer name to the existing SO1002 order and product fields. See the
[local activation runbook](order-dossier-activation.md). The source fixture
contains the ordered product and quantity on `customer_orders`, with unit
unset for SO1002. It does not contain a separate sales-order line entity.

Separately, the original prompt `SO1002订单是什么` succeeded in a fresh Edge
session in the replenishment application (`session_7ecd1bebe8d29c7db8614f0d`).
The model made four governed queries and showed Confirmed, quantity 200, and
both delivery dates (2026-04-12). It explicitly said it had not queried the
linked product in that turn. The narrower quantity lookup also succeeded in
the existing conversation (`exe_31994af6e8b3481aa57b2506ea51ae61`).

After activating the new fields, Edge queried customer and order creation time
in the replenishment app (`session_26d147eda954e8df2c4c6d25`) and cross-business
pilot (`session_b1698cc8d098a117534b6ed5`, release
`release_b6a10b2ffc85cb5b38cd2e3d`). Both returned 华南渠道客户 and
2026-04-01 09:10:00 with three governed execution references each.

Under the latest releases, Edge also verified FG_A100 / 智能网关A100 / ordered
quantity 200 (`session_63e49cdeb5a1e517ebfa27b5`), replenishment at target 350
with four material rows (`exe_182e4507824645f3a6a0297890556da3`), and real
Neo4j alternatives for BL-02 (`exe_653e732c6f4d41028cbf2df7520df32f`). To replay:

```sh
cd frontend
node scripts-check-local-order-chat.cjs app_fc02ffb7323afb8284a6d236 app_58321ea49e04ecc0129902e3
```
