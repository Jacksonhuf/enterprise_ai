# ABC-VAL order dossier candidate

`abc-val-order-dossier` is a separate candidate derived from the effective
`abc-val-chain` A5 release. It keeps the existing B1 anchor, C1 resource
revisions, and order and customer IRIs. It adds only these mappings:

| Query field under `customer-order` | Approved B1 v1.1.0 term | Initialized MySQL source |
| --- | --- | --- |
| `customer-order.created_at` | `sc:created_at` (`CustomerOrder` → `xsd:dateTime`) | `customer_orders.created_at` (`DATETIME NOT NULL`, values recorded in UTC by source convention; the mapping does not add a timezone suffix) |
| `customer_ref` | `sc:customer_ref` (`CustomerOrder` → `Customer`, inverse of `sc:places`) | `customer_orders.order_id` → `customer_orders.customer_id` → exact `customers.customer_id` |

No B1 release or schema migration is needed for the initialized source. The
small legacy ABC PoC fixture and original demo seed lack `created_at`; do not
stage this candidate against them or substitute another date. The initialized
orders table supplies the header's existing item association. It does not supply
a separate sales-line grain for this candidate.

## Activation procedure for an authorized operator

1. Confirm the effective base release and C1 bindings target the initialized
   MySQL tables (`customer_orders`, `customers`, `finished_items`). Check the
   exact approved B1 anchor and active A1/A6 asset, that C1 sees `created_at` as
   `dateTime`, and that each order's customer key matches a customer exactly.
   A5 validates join structure and types; review actual join coverage as well
   because the initialized DDL does not declare a customer foreign key.
2. Using the configured A5 service and operator evidence, call
   `prepare_order_dossier_mapping(a5, evidence, expected_revision=None)` to
   create the draft, or pass the current draft revision to revise it. Verify that
   only the two items above were added. Record the candidate revision and
   `candidate_digest(snapshot.candidate)` for review.
3. Use the authorized A5/C2 publication flow for
   `RuntimeKey(asset_id=<approved asset>, mapping_id="abc-val-order-dossier")`.
   Bind approval to the reviewed revision, its digest, the expected A5 generation,
   and the current C2 pointer for this key. Prepare the C2 candidate, load its
   exact OBDA and ontology on a separate read-only Ontop binding, validate it, and
   activate it with the expected current config and a valid confirmation. Keep the
   existing base release and runtime pointer in place.
4. Verify the new config with application-specific grants for both `LIST`
   queries. Check that `created_at` comes back as a typed literal and
   `customer_ref` as a customer IRI. Supply a bounded authorized order subject set
   for both queries and a separately authorized customer object set for the
   relationship. Verify out-of-scope orders and customer targets cannot be
   returned, including requests for a known order outside the grant. Confirm the
   legacy fields still behave as expected before directing any consumer to the new
   config. Any consumer allowlist or scope provisioning is a separate change;
   registering a mapping does not grant query access.

The existing base/replenishment seed commands do not provision this mapping ID.
These are service-level steps; the candidate code does not activate or deploy
anything.
