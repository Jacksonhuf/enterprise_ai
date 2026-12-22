# Local Cognara publication for the T04 C1 graph

Use this procedure with the existing loopback development stack. The live graph
is the read-only Neo4j fixture provisioned by `c1-neo4j.sh`. The local ABC adapter
adds a fixture A4 context for the signed delegated demo user and one graph asset;
it does not register or publish an asset in the shared A4 database.

1. Create a blank Cognara app named `cognara-c1-neo4j-local`; keep the `app_…`
   identifier that the API assigns. Grant only `demo-user` in tenant `42` and
   scope `east` the app's `application.edit`, `application.publish`, and
   `application.use` actions. Grant only the resulting application
   `asset.context.read` and `execution.invoke` for asset
   `f5406c9bee6d430992be8ec0c8c88972`.
2. Restart the existing loopback ABC process using
   `TRUSTED_HOST_ADAPTER=local_c1_neo4j:build_bindings`,
   `TRUSTED_HOST_ENV=test`, and `C1_LOCAL_PUBLISHED_APP_ID` set to the generated
   ID. Keep the approved local Neo4j reader and the existing signed delegation
   configuration. D/E must have `DE_A4_MODE=abc`, `DE_GRAPH_MODE=http`,
   `DE_FG_DOWNSTREAM=integrated`, and both `DE_A4_URL` and `DE_GRAPH_URL` pointing
   at local ABC. Check ABC `/readyz` and D/E `/healthz`.
3. Save the app draft with its existing local model, the exact asset reference,
   only `cognitive_execute_task`, and no service reference. Guide the model to
   use capability `GRAPH_QUERY` and a payload of `start`, `predicate`,
   `direction`, `depth`. The predicate and node identifiers come from
   `c1-neo4j.sh describe`. `BL-02` uses `OUT`; `ALT-01` and `ALT-02` use `IN`;
   the allowed depth is 1. Run the regular release check and publish as
   `demo-user`. Start a new session for each direction to bind it to the new release.

To include one additional shared demo app while keeping the dedicated app and
the configured pilot, set `C1_LOCAL_SHARED_APP_ID` to that app's generated ID
on the same loopback ABC instance and restart it. Keep `TRUSTED_HOST_ENV=test`,
`C1_LOCAL_PUBLISHED_APP_ID`, and any existing `C1_LOCAL_PILOT_APP_ID` unchanged.
The shared ID must be distinct and match `app_` followed by 24 lowercase hex
digits; wildcards and lists are rejected. Only the existing signed `42/demo-user`
delegation can read the same bounded fixture. This setting does not grant F/G
permissions. To remove only the shared app, unset `C1_LOCAL_SHARED_APP_ID` and
restart local ABC with the other settings unchanged.

The 2026-12-19 run used app `app_b597f4f29e0c3385087b3e31`, release
`release_f0c79a2a85a515f9252f3c27`. The OUT execution
`exe_3a77618d00214c69af5193e5f5fbd03d` observed BL-02 and both alternatives
(3 nodes, 2 edges); IN execution `exe_f61651dfd3ba4114ad66c99120182ae5`
observed ALT-01 and BL-02 (2 nodes, 1 edge). The public execution evidence
endpoint returns metadata only: the legacy exporter must not replay stored C1
facts. The trusted D/E execution receipts record the C1 graph slice and proof.

To disable this app, use the local demo admin to revoke the following precise
grant IDs via `DELETE /api/v1/cognitive/governance/grants/{id}`. For fresh
provisioning, use the grant IDs returned by that run instead.

| Grant | ID |
| --- | --- |
| `application.edit` | `grant_27c3862a2f63306ef820e9ca` |
| `application.publish` | `grant_e24c00b022f6806a71f6d88f` |
| `application.use` | `grant_93e8aba83dfd5027dfd71b0e` |
| `asset.context.read` | `grant_d98f310cf6acaf7478d21e3d` |
| `execution.invoke` | `grant_b6b59283f9cc25d164728b69` |

To remove the published fixture A4 context entirely, unset
`C1_LOCAL_PUBLISHED_APP_ID`, `C1_LOCAL_PILOT_APP_ID`, and `C1_LOCAL_SHARED_APP_ID`,
then restart local ABC with its prior launch configuration
(`TRUSTED_HOST_ENV=preprod` on this stack). This restores the previous local
graph binding. Check that the app no longer appears to `demo-user` under
`purpose=USE`. The rollback does not restore a whole F/G snapshot or remove
prior audit records.
