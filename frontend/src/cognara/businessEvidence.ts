type Row = Record<string, unknown>;
const record = (v: unknown): Row => v && typeof v === "object" && !Array.isArray(v) ? v as Row : {};
const list = (v: unknown): unknown[] => Array.isArray(v) ? v : [];
const number = (v: unknown): string | null =>
  (typeof v === "number" && Number.isFinite(v)) || (typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v)) ? String(v) : null;

// These descriptions mirror the registered calculation, not an inference from a rule name.
const replenishment = "先从目标订单数量中扣除可用成品，得到需要生产的数量；再按物料清单中的用量和损耗计算各物料需求，扣除该物料的可用库存，得到原始缺口。库存足够时缺口为零。本计算不包含替代料、后续到货和交期承诺。";
export function businessEvidence(value: unknown, graph: unknown) {
  const basis = record(record(value).calculation_basis);
  const rules = list(basis.rules_applied).map(record);
  const nodes = list(record(record(graph).graph).nodes).map(record);
  const ruleDescriptions: string[] = [];
  const facts: string[] = [];
  for (const rule of rules) {
    const id = String(rule.id || "");
    if (id === "rule.fg.so1002_replenishment") ruleDescriptions.push(replenishment);
    const inputs = record(rule.inputs);
    const qty = number(inputs.target_quantity);
    if (qty !== null) facts.push(`本次按目标订单数量 ${qty} 计算。`);
    const result = record(rule.result);
    const detail = record(rule.detail || result.detail);
    // The registered rule returns its result table in detail; old records may store it directly.
    const table = Array.isArray(detail.rows) ? detail : result;
    const columns = list(table.columns).map(c => String(record(c).name || ""));
    for (const row of list(table.rows)) {
      if (!Array.isArray(row) || !columns.includes("原始缺口")) continue;
      const name = row[columns.indexOf("物料")];
      const required = number(row[columns.indexOf("需求量")]);
      const available = number(row[columns.indexOf("当前可用")]);
      const gap = number(row[columns.indexOf("原始缺口")]);
      if (typeof name === "string" && required !== null && available !== null && gap !== null)
        facts.push(`${name}：需要 ${required}，当前可用 ${available}，原始缺口 ${gap}。`);
    }
    const numeric = Array.isArray(rule.result) ? {} : detail;
    const demand = number(numeric.demand_qty), available = number(numeric.available_qty);
    if (demand !== null && available !== null) facts.push(`需求数量 ${demand}，可用数量 ${available}。`);
  }
  for (const node of nodes) {
    if (node.type !== "业务规则") continue;
    const props = record(node.properties);
    const description = props["规则内容"];
    if (typeof description === "string" && /[\u4e00-\u9fff]/.test(description)) ruleDescriptions.push(description);
    if (String(node.id).endsWith("rule.fg.so1002_replenishment") || /so1002_replenishment/.test(String(node.content)))
      ruleDescriptions.push(replenishment);
  }
  return {
    rules: [...new Set(ruleDescriptions)],
    facts: [...new Set(facts)],
    ruleResult: [...new Set(ruleDescriptions)].join("\n") || "本次记录未提供规则正文，暂时无法说明规则的具体条件。",
    conclusion: facts.some(f => f.includes("当前可用") || f.includes("可用数量")) ? [...new Set(facts)].join("\n") : `${facts.join("\n")}${facts.length ? "\n" : ""}本次依据记录没有保存可核对的需求量、可用量和缺口明细，暂时无法从这份记录还原计算结论。请重新计算并核对数据来源。`,
  };
}
