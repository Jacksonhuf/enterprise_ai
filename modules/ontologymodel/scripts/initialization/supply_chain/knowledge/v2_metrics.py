"""Portable V3 selections. C1 revisions and A5 digests are resolved at installation."""
from .v2_forms import subject


def templates(digest, mappings):
    result = {}

    def metric(code, title, definition, table, columns, axes, date_field=None):
        group, = (name for name, spec in mappings.items()
                  if spec["kind"] == "RELATIONAL" and table in spec["tables"])
        obj = mappings[group]["tables"][table]
        anchor = subject(obj["iri"].split("#")[-1], digest)

        def path(column):
            iri, = (f["iri"] for f in obj["fields"] if f["column"] == column)
            return dict(field=dict(anchor, kind="DATATYPE_PROPERTY", iri=iri))

        def total(col):
            return dict(op="SUM", id=col, unit="EA", field=path(col), collection="INDEPENDENT")

        if table == "metric_results":
            source = dict(mode="RESULT", measure="value", dimensions=list(axes), row_key=[obj["key"]],
                          grain=[*axes, "period_start"], batch="t04-otd-20260702-v1", date_column=date_field,
                          time_role="COMMITTED_DATE", merge="NONE")
        else:
            expression = total(columns[0])
            if len(columns) == 2:
                expression = dict(op="SUB", left=expression, right=total(columns[1]))
            source = dict(mode="FACTS", expression=expression, dimensions=[path(k) for k in axes])
            if date_field:
                source["date_field"] = path(date_field)
        form = dict(name=title, domain=anchor["domain"], subject=anchor, definition=definition,
                    execution_version=3, kind="B2_METRIC", unit="%" if source["mode"] == "RESULT" else "EA",
                    scale=2 if source["mode"] == "RESULT" else 4,
                    date_policy="FIELD" if date_field else "NONE", source=source)
        result[code] = dict(group=group, table=table, axes=axes, form=form)

    stock = dict(table="inventory", axes=("plant_id", "item_id", "storage_location"))
    for key, name, meaning, column in (
        ("onhand", "库存现货量", "库位实存量，含已预留部分。", "on_hand_qty"),
        ("reserved", "库存预留量", "其他需求已占用量，可超过实存。", "reserved_qty"),
        ("available", "库存即时可用量", "各库位现货减预留后逐行取非负值，不含在途，未扣安全库存。", "available_qty"),
    ):
        metric(key, name, "按工厂、物料、库位统计各厂基准时点的" + meaning +
               "四月 PLANT1 与六月 P-N、P-S 分开解读。", columns=(column,), **stock)
    metric("outstanding", "采购未收数量", "基准时点订购量减已收量。不得与同一采购行的在途拆分重复相加。",
           "purchase_orders", ("ordered_quantity", "received_quantity"), ("plant_id", "item_id", "po_id"))
    metric("ordered", "客户订单需求量", "按要求交付日汇总客户订单数量，含已交付单，未扣已交量。",
           "customer_orders", ("quantity",), ("plant_id", "item_id", "order_id"), "requested_date")
    metric("planned", "工单计划生产量", "按工厂、物料和工单汇总计划量，包含各状态工单，不能代替完工量。",
           "production_orders", ("quantity",), ("plant_id", "item_id", "prod_order_id"))
    metric("otd", "战略客户准时交付率", "六月北厂战略客户按承诺日归属，取每单最终承诺，按时单数除以到期单数。仅取已核对的月度结果，禁止累计百分比。",
           "metric_results", (), ("plant_id", "customer_grade"), "period_start")
    return result
