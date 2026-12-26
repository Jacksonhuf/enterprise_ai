"""Authoring examples. No precomputed evidence or business verdict is supplied."""

from copy import deepcopy


def section(text):
    return [dict(segments=[dict(text=text)])]


def form(domain, name, objective, view, steps):
    return dict(kind="B32_METHOD", name=name, domain=domain,
                content=dict(definition=objective, sections=dict(objectives=section(objective)),
                             perspectives=[dict(id="main", name=view, description=section(view))], steps=steps))


def step(uid, name, *segments, **kw):
    return dict(id=uid, perspective="main", name=name, method=[
        dict(text=s) if isinstance(s, str) else s for s in segments], **kw)


def output(key, name, **shape):
    return dict(result=dict(id=key, name=name, role=key, **shape))


def prior(uid, role, purpose, **shape):
    return dict(prior=dict(step_id=uid, result_id=role, role=role, purpose=purpose, **shape))


def budget(domain):
    return form(domain, domain + "-budget", "申请金额是否超过可用额度", "按申请部门和预算期间核对", [
        step("balance", "核对额度", "按批准预算和已占用金额确定", output("available", "可用额度", unit="CNY")),
        step("evaluate", "核对申请", "将本次申请金额与", prior("balance", "available", "额度上限", unit="CNY"),
             "比较，超额时提示复核。", output("note", "复核说明"))])


def supply(domain, references=()):
    steps = [
        step("S01", "核对需求", "按订单、日期和有效 BOM 展开并保留逐行贡献",
             output("demand", "净需求", unit="EA", grain="item"), output("lines", "需求明细", grain="line")),
        step("S02", "核对供给", "对齐", prior("S01", "demand", "需求范围", grain="item"), "的物料、时点和单位",
             output("available", "预计可用", unit="EA", grain="item"), output("coverage", "供给证据范围")),
        step("S03", "判断库存满足", prior("S01", "demand", "所需数量", unit="EA"),
             prior("S02", "available", "可用数量", unit="EA"), "证据不全保留未知",
             output("verdict", "库存满足判断"), output("gap", "已确认缺口", unit="EA")),
        step("S04", "核验替代准入", prior("S01", "lines", "待评价行", grain="line"),
             "按 CR-03 逐项核验硬约束，不以偏好补足未知", output("approved", "通过约束的候选"),
             necessity="CONDITIONAL", condition=[dict(runtime="要求评价替代"), dict(text=" = 是 AND "),
                                                prior("S03", "gap", "缺口", unit="EA"), dict(text=" > 0")]),
        step("S05", "比较替代方案", "仅比较", prior("S04", "approved", "准入依据"),
             output("choice", "方案建议"), necessity="OPTIONAL"),
        step("S06", "汇总齐套情况", prior("S03", "verdict", "库存结论"), prior("S03", "gap", "缺口"),
             dict(before="S04", necessity="OPTIONAL"), dict(before="S05", necessity="OPTIONAL"),
             "区分未评价与不满足，后续建议不执行", output("report", "齐套说明"))]
    body = form(domain, domain + "-supply", "物料是否齐套", "按订单与需求行核对", steps)
    body["references"] = []
    for i, use in enumerate(references):
        ref = use.model_dump(mode="json", exclude_none=True)
        ref["ref_id"] = f"ref{i}"
        if use.position == "method":
            ref["position"] = "objectives"
            segments = body["content"]["sections"]["objectives"][0]["segments"]
        else:
            segments = next(s["method"] for s in steps if s["id"] == use.position)
        segments.append(dict(ref_id=ref["ref_id"]))
        body["references"].append(ref)
    return body


def confirm(body, check):
    """A test author explicitly accepts each intended edge in order via the public check response."""
    result = deepcopy(body)
    for step in result["content"]["steps"]:
        links = [p for field in ("method", "condition") for p in step.get(field, [])
                 if "prior" in p or "before" in p]
        if links:
            known = {s["id"]: s for s in check(result)["steps"]}
            for link in links:
                source = link.get("prior", link)
                key = source.get("step_id", source.get("before"))
                assert not known[key]["blocked"], key
                source["signature"] = known[key]["signature"]
    return result
