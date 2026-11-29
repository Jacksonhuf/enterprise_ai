"""Fixed discovery expectations from the BE-11 definitions and the unmodified TTL."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Case:
    name: str
    query: str
    top: str | None
    expected: tuple[str, ...]
    unit: str | None = None
    edge: tuple[str, str, str] | None = None
    options: dict = field(default_factory=dict)


CASES = (
    Case("KA abbreviation", "KA", "ka", ("ka",)),
    Case("KA formal name", "重点客户", "ka", ("ka",)),
    Case("KA alias", "Key Account", "ka", ("ka",)),
    Case("OTD abbreviation", "OTD", "otd", ("otd", "metric"),
         edge=("B2/definition", "INCOMING", "metric")),
    Case("OTD lowercase", "otd", "otd", ("otd", "metric")),
    Case("OTD full width", "ＯＴＤ", "otd", ("otd", "metric")),
    Case("metric exact asset ID", "{metric}", "metric", ("metric",)),
    Case("metric formal name with hard kind", "订单履约及时率", "metric", ("metric",),
         options={"kind": "B2_METRIC"}),
    Case("unfiltered ambiguous name", "订单履约及时率", None, ("otd", "metric")),
    Case("rule exact name", "交付异常判定", "rule", ("rule",)),
    Case("B1 exact IRI", "{sc}CustomerOrder", "b1", ("b1",), "CustomerOrder"),
    Case("B1 local name", "CustomerOrder", "b1", ("b1",), "CustomerOrder"),
    Case("B1 label", "客户战略等级", "b1", ("b1", "metric"), "priority_level"),
    Case("B1 near spelling", "CustmerOrder", "b1", ("b1",), "CustomerOrder"),
    Case("partial phrase", "履约及时", None, ("otd", "metric")),
    Case("ontology relation", "customer_ref", "b1", ("b1",), "customer_ref",
         edge=("B1/TTL", "OUTGOING", "b1")),
    Case("A5 reverse lookup", "priority_level", "b1", ("b1", "ka"), "priority_level",
         edge=("A5/ordinary", "INCOMING", "ka")),
    Case("raw clues and expansions", "KA 客户的 OTD 为什么下降", None, ("ka", "otd", "metric"),
         options={"clues": ("KA", "客户", "OTD"), "expanded": ("订单履约", "交付及时性"),
                  "prefer_kinds": ("B2.2", "B3.2")}),
    Case("short false positive", "OTX", None, ()),
    Case("unrelated", "举重决赛场次", None, ()),
)
