"""05N independent client for approved local ABC calls. No external consumer or write authority."""

import argparse
from decimal import Decimal

from . import local_02_context as context, local_02_result as result
from . import local_02_collections as facts, local_02_evidence as graph
from .local_02_supply import Supply, k, require


def scenario_a():
    scope = context.ContextScope(result.Local(), False)
    page = scope.reader().discover(scope.local.e)
    require({item["asset_id"] for item in page["items"] if item["status"] == "EFFECTIVE"}
            == {context.ASSET, context.METRIC}, "Wrong effective catalog")
    print("A discovery", [item["kind"] for item in page["items"]])
    context.verify(scope)
    audit = result.Result()
    audit.negatives()
    require({x["order"] for x in audit.snapshot["contributors"]} == {f"SO-00{i}" for i in range(1, 5)}
            and sorted(audit.scopes)[-1].startswith("contribution/SO-004/"), "Unexpected contribution keys")
    # Separately compare the authorized source ledger. Never put this code inside measured_result.
    require(audit.independent() == audit.snapshot, "OTD ledger drift")
    value = Decimal(100) * audit.row["qualified_count"] / audit.row["eligible_count"]
    require(value == Decimal("75.00") == Decimal(audit.row["value"]), "OTD audit differs")
    print("A independent", audit.row["qualified_count"], audit.row["eligible_count"], audit.selection.binding_id,
          result.stamp(audit.requested), audit.status_row.activation_event_ref, flush=True)
    result.measured_result()


def scenario_b():
    knowledge = Supply()
    knowledge.inspect()
    knowledge.verify()
    main, alternate = facts.connect()
    response = main.execute()
    facts.reconcile(response, main.host.data["scenarios/independent-oracle"]["SC-02"])
    print("B separate input", alternate.host.data["scenarios/scenarios"]["SC-03"]["order"], flush=True)
    graph.Evidence(alternate.host).verify(alternate, False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("A", "B"))
    parser.add_argument("--confirm-local-development", required=True, action="store_true")
    args = parser.parse_args()
    with k.daily.serialized():
        if args.scenario == "A":
            scenario_a()
        else:
            scenario_b()


if __name__ == "__main__":
    main()
