type Row = Record<string, unknown>;
const record = (v: unknown): Row => v && typeof v === "object" && !Array.isArray(v) ? v as Row : {};
const list = (v: unknown): unknown[] => Array.isArray(v) ? v : [];
const number = (v: unknown): string | null =>
  (typeof v === "number" && Number.isFinite(v)) || (typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v)) ? String(v) : null;

// These descriptions mirror the registered calculation, not an inference from a rule name.
const replenishment = "先从目标订单数量中扣除可用成品，得到需要生产的数量；再按物料清单中的用量和损耗计算各物料需求，扣除该物料的可用库存，得到原始缺口。库存足够时缺口为零。本计算不包含替代料、后续到货和交期承诺。";
export function businessEvidence(value: unknown, graph: unknown) {
  const governed = list(record(value).source_references).some(source => record(source).source === "GOVERNED_C2");
  const basis = record(record(value).calculation_basis);
  const rules = list(basis.rules_applied).map(record);
  // The browser validation adapter already projects its table directly.
  if (Array.isArray(record(basis.result).rows)) rules.push({ result: basis.result });
  const nodes = list(record(record(graph).graph).nodes).map(record);
  const governedSource = list(record(value).source_references)
    .some(source => record(source).source === "GOVERNED_C2");
  const ruleDescriptions: string[] = [];
  const facts: string[] = [];
  let hasAmounts = false;
  let dataSource: string | null = null;
  let businessMaterials: string | null = null;
  const isValidationReplenishment = governedSource || rules.some(rule => rule.id === "rule.fg.so1002_replenishment");
  for (const rule of rules) {
    const id = String(rule.id || "");
    if (id === "rule.fg.so1002_replenishment") ruleDescriptions.push(replenishment);
    const inputs = record(rule.inputs);
    const result = record(rule.result);
    const detail = record(rule.detail || result.detail);
    // The registered rule returns its result table in detail; old records may store it directly.
    const table = Array.isArray(detail.rows) ? detail : result;
    const columns = list(table.columns).map(c => String(record(c).name || ""));
    const savedInputs = id === "rule.fg.so1002_replenishment" ? record(detail.calculation_inputs) : {};
    const target = number(savedInputs.target_quantity ?? inputs.target_quantity);
    const finished = number(savedInputs.finished_available);
    const production = number(savedInputs.production_quantity);
    const supplies: string[] = [];
    if (target !== null) facts.push(`本次按目标订单数量 ${target} 计算。`);
    if (target !== null && finished !== null && production !== null) {
      facts.push(Number(target) <= Number(finished)
        ? `可用成品已覆盖目标数量，待生产 ${production} 件。`
        : `目标 ${target} 件 − 可用成品 ${finished} 件 = 待生产 ${production} 件。`);
    }
    for (const row of list(table.rows)) {
      if (!Array.isArray(row) || !columns.includes("原始缺口")) continue;
      const name = row[columns.indexOf("物料")];
      const required = number(row[columns.indexOf("需求量")]);
      const available = number(row[columns.indexOf("当前可用")]);
      const gap = number(row[columns.indexOf("原始缺口")]);
      if (typeof name === "string" && required !== null && available !== null && gap !== null) {
        hasAmounts = true;
        const factor = number(record(savedInputs.material_factors)[name]);
        supplies.push(`${name}可用 ${available} 件${factor !== null ? `（每生产 1 件成品按 ${factor} 件计）` : ""}`);
        const amounts = `${name}：需要 ${required}，当前可用 ${available}，原始缺口 ${gap}。`;
        facts.push(production !== null && factor !== null
          ? `${amounts} 需求：${production} × ${factor} = ${required}；${Number(available) >= Number(required) ? "可用库存覆盖需求，缺口为 0。" : `缺口：${required} − ${available} = ${gap}。`}`
          : amounts);
      }
    }
    if (id === "rule.fg.so1002_replenishment" || governedSource && detail.c2_query_count !== undefined) {
      const order = typeof inputs.order_id === "string" && /^[A-Z0-9_-]{1,32}$/.test(inputs.order_id)
        ? `订单 ${inputs.order_id}` : "本次订单";
      const finishedItem = typeof detail.finished_item_id === "string" && /^[A-Z0-9_-]{1,48}$/.test(detail.finished_item_id)
        ? `，确认其成品物料编号为 ${detail.finished_item_id}` : "";
      if (governed) businessMaterials = `按供应链补货模型核对${order}${finishedItem}，并读取用于计算的物料清单和可用库存。`;
      const date = typeof detail.snapshot_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(detail.snapshot_date)
        ? `（业务时点 ${detail.snapshot_date}）` : "";
      dataSource = [
        governedSource || governed ? `本次从受权数据源查询订单、物料清单和可用库存${date}。库存为业务快照，不是实时库存。`
          : `本次没有查询实时库存，使用的是本地合成验证数据${date}。`,
        ...(target !== null ? [`订单目标 ${target} 件来自本次提问。`] : []),
        ...(finished !== null ? [`可用成品 ${finished} 件。`] : []),
        ...(supplies.length ? [`${supplies.join("；")}。`] : []),
        ...(production === null ? ["这条记录没有保存完整的待产数量和物料用量系数，不能复核完整推导。新算一轮可查看完整依据。"] : []),
      ].join("\n");
      if (production !== null && supplies.length) facts.push("带小数的用量系数乘以待产数量，可能得到小数需求；按每件 1 件计的物料，需求量与待产数量相同。缺口按上述数值计算，未按整件采购取整。");
    }
    const numeric = Array.isArray(rule.result) ? {} : detail;
    const demand = number(numeric.demand_qty), available = number(numeric.available_qty);
    const gap = number(numeric.gap_qty ?? rule.result);
    if (demand !== null && available !== null && gap !== null) {
      hasAmounts = true;
      facts.push(`需求数量 ${demand}，可用数量 ${available}，缺口数量 ${gap}。`);
    }
  }
  for (const node of nodes) {
    if (node.type !== "业务规则") continue;
    if (node.id === "rule:rule.fg.so1002_replenishment") {
      ruleDescriptions.push(replenishment);
      continue;
    }
    const description = record(node.properties)["规则内容"];
    if (typeof description === "string" && /[\u4e00-\u9fff]/.test(description)) ruleDescriptions.push(description);
  }
  return {
    rules: [...new Set(ruleDescriptions)],
    facts: [...new Set(facts)],
    dataSource,
    businessMaterials,
    ruleResult: [...new Set(ruleDescriptions)].join("\n") || "本次记录未提供规则正文，暂时无法说明规则的具体条件。",
    conclusion: hasAmounts
      ? [...new Set([...facts, ...(isValidationReplenishment ? [governedSource || governed
        ? "以上按本次查询的库存快照计算，不构成交期承诺。"
        : "以上使用合成验证数据，不代表实际库存，也不构成交期承诺。"] : [])])].join("\n")
      : [...new Set([...facts, "本次依据记录没有可核对的需求量、可用量和缺口明细，无法用这份记录复核结论。请重新计算并核对数据来源。"])].join("\n"),
  };
}
