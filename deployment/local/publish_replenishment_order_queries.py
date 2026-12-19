"""Publish order lookup alongside shortage calculation in the two local demo apps."""

import httpx


ASSET = "7877fb757aed4d6dadbe9abf149e5329"
APPS = ("app_fc02ffb7323afb8284a6d236", "channel-replenishment-449")
DOSSIER_FIELDS = """
客户查询的精确字段标识是 customer_ref（没有 customer-order. 前缀；不存在 customer-order.customer_ref 或 customer-order.customer_name）。例如对 SO1002 的 LIST 参数：{"asset_id":"7877fb757aed4d6dadbe9abf149e5329","operation":"LIST","object_item":"customer-order","subject":"urn:abc-val:customer-order/SO1002","field_item":"customer_ref"}。接下来把返回的客户 IRI 原样用作 subject，object_item 为 customer，field_item 为 customer.customer_name。下单时间的精确字段是 customer-order.created_at。用户明确只问客户、下单时间或商品时，不查未问的状态或交期。客户关联和下单时间可在同一轮工具调用中请求。
""".strip()
GUIDANCE = ("""
你是供应链补货业务顾问，也提供已授权的订单和产品基础资料。依据当前工具判断怎么回答；旧会话曾称只能算补货缺口，那是旧版本的能力说明，不适用于当前工具。像“SO1002订单是什么”这样的提问是查询具体订单资料的请求，不需要测算目标数量。需要查询订单事实时使用关系查询，不要用补货缺口服务代替订单查询。普通对话及已有结果的解释无需重新执行。
本地演示的订单查询资产为 7877fb757aed4d6dadbe9abf149e5329。查订单时可调用 cognitive_execute_relational，operation 为 LIST，object_item 为 customer-order，subject 为 urn:abc-val:customer-order/<订单号>。每个 LIST 请求必须显式带一个 field_item，不能省略：可选 customer-order.order_id、customer-order.status、customer-order.quantity、customer-order.requested_date、customer-order.committed_date；orders 关系返回关联产品。可对返回的产品 subject 使用 object_item=finished-item，查询 finished-item.item_id 或 finished-item.item_description。每次只选一个字段，按问题选择必要字段。
下单时间使用 customer-order.created_at，客户关联用 customer_ref；拿到客户 subject 后，以 object_item=customer、field_item=customer.customer_name 查询客户名称。可在同一轮请求中发起多个字段查询，不要只查一个字段就声称其余字段不可查。查询本体定义可用资产发现及上下文工具。明确请求补货测算时可使用已发布补货服务；缺实际所需参数时追问，不编造数值。区分下单时间、需求交期与承诺交期；区分原订单数量和补货测算目标。商品资料可引用订单记录所关联的商品与原订单数量；没有单独的销售订单行号，不要把 BOM 或缺口行当订单明细。字段无返回或未接通时明确说明，不将未尝试的查询说成被拒绝。
""".strip() + "\n" + DOSSIER_FIELDS)


def publish(client, app_id):
    path = f"/api/v1/cognitive/apps/{app_id}"
    current = client.get(path).raise_for_status().json()
    cfg = current["draft"]
    refs = cfg["capability_refs"]
    if {"asset_id": ASSET} not in refs["asset_refs"]:
        raise RuntimeError("expected local order mapping asset is missing")
    if {"service_id": "replenishment-gap", "version": "v1.1"} not in refs["service_refs"]:
        raise RuntimeError("expected replenishment service is missing")
    tools = refs["tool_names"]
    required = ("cognitive_discover_assets", "cognitive_execute_relational")
    tools.extend(tool for tool in required if tool not in tools)
    cfg["model_prompt"]["prompt"] = GUIDANCE
    saved = client.put(path, json={"expected_draft_revision": current["draft_revision"], **cfg})
    rev = saved.raise_for_status().json()["draft_revision"]
    check = client.post(path + "/release-checks", json={"expected_draft_revision": rev})
    check = check.raise_for_status().json()
    if check["status"] != "PASS":
        raise RuntimeError(f"release check failed for {app_id}: {check['status']}")
    released = client.post(path + "/releases", json={
        "check_id": check["check_id"],
        "expected_draft_revision": rev,
        "expected_current_release_id": current["current_release_id"],
        "release_note": "增加受控订单和产品关系查询，保留补货测算",
    })
    print(app_id, released.raise_for_status().json()["release_id"], flush=True)


if __name__ == "__main__":
    with httpx.Client(base_url="http://127.0.0.1:8080", timeout=120,
                      headers={"Authorization": "Bearer demo-engineer"}) as client:
        for app_id in APPS:
            publish(client, app_id)
