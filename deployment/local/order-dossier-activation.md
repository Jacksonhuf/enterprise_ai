# WSL abc-470 order dossier activation

This is a one-time local cutover for asset `7877fb757aed4d6dadbe9abf149e5329`, mapping
`abc-val-replenishment`. It extends the existing asset because the local trusted host
loads one C2 manifest. Do not run it against another stack. A5 remains the mapping
authority; C2 checks the release, compiles Ontop and enforces delegated scope.

| C2 `LIST` selector | Authorized subject | Authorized object |
| --- | --- | --- |
| `customer-order / customer-order.created_at` | `urn:abc-val:customer-order/SO1002` | – |
| `customer-order / customer_ref` | `urn:abc-val:customer-order/SO1002` | `urn:abc-val:customer/CUST_KEY_01` |
| `customer / customer.customer_name` | `urn:abc-val:customer/CUST_KEY_01` | – |

Tenant, user, applications and all 24 previous selectors are unchanged. The existing
customer name mapping is reused. The order creation value is a MySQL `DATETIME`,
represented as `xsd:dateTime` without a timezone suffix; it is distinct from requested
and committed dates. The live source uses different MySQL collations on the customer
keys; the generated relationship retains the C2 compiler's byte equality predicate.
Bounded Ontop queries against the actual source verified the customer join; no source
schema alteration or SQL query surface was introduced.

From the local WSL checkout, the operator runs:

```sh
sudo /opt/abc/venv/bin/python deployment/local/activate_order_dossier.py preview
# After review and during the agreed local cutover window:
sudo /opt/abc/venv/bin/python deployment/local/activate_order_dossier.py apply
curl --fail http://127.0.0.1:18082/readyz
```

`preview` writes draft revision 3 only if the baseline A5 release is revision/generation
2/2 and the C2 pointer is revision 6. It starts a separate read-only Ontop listener on
127.0.0.1:18732 and compares all old scoped result sets plus the three new ones. `apply`
repeats these checks, pins A5 candidate digest
`eccee031d9d5cc144edce0142a6b769f25815d0766ad9400474f367e80e515d1`, checks the
approved A1/A6 asset, and confirms through C2 that the exported bundle exactly equals
the preview before activation. The operator must explicitly approve the input and
cutover separately; preview output is evidence, not a reusable authorization grant.
The script reads existing service configuration locally without printing credentials or
writing them into the repository. Preview output reports selector types, omitting row values.

The prior manifest, policy, and state are preserved under
`/var/lib/abc-470/order-dossier-r3/` with restricted permissions. The old Ontop listener
on 127.0.0.1:18731 and its bundle remain as rollback inputs. Once A5 is published,
restoring the old manifest alone cannot work: C2 revision 6 no longer matches its
dependencies. If the cutover fails after publication, the script republishes A5 revision
2 at a fresh generation, prepares and validates a new C2 revision against the previous
Ontop bundle, verifies byte equality, updates the matching dependency projections, and
waits for ABC readiness. Early failures before formal publication restored ABC on revision
6. The post-publication rollback path was not triggered on the successful cutover.

The live cutover reached C2 revision 7,
`340cbe10b3f6064c275f5865619f6f4403940c416a8b58b8cbd3ee4c17bb0eb3`, and dependency
revision `49d48f003735ed715199b82699c9c8e0ff134790a21aa9ca7f0eda9ef6bd9e74`.
All 27 scoped selectors executed successfully through C2. The new selectors returned the
order creation time, its customer IRI and the customer name from Ontop. Out-of-scope
order and customer requests were denied. The local C2 audit stream records activation
and the denials; positive calls have C2 call IDs, configuration, scope reference and
generated query digest. No positive audit receipt is claimed.
