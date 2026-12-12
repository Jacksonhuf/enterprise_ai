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
  // The browser validation adapter already projects its table directly.
  if (Array.isArray(record(basis.result).rows)) rules.push({ result: basis.result });
  const nodes = list(record(record(graph).graph).nodes).map(record);
  const ruleDescriptions: string[] = [];
  const facts: string[] = [];
  let hasAmounts = false;
  const isValidationReplenishment = rules.some(rule => rule.id === "rule.fg.so1002_replenishment");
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
      if (typeof name === "string" && required !== null && available !== null && gap !== null) {
        hasAmounts = true;
        facts.push(`${name}：需要 ${required}，当前可用 ${available}，原始缺口 ${gap}。`);
      }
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
    ruleResult: [...new Set(ruleDescriptions)].join("\n") || "本次记录未提供规则正文，暂时无法说明规则的具体条件。",
    conclusion: hasAmounts
      ? [...new Set([...facts, ...(isValidationReplenishment ? ["以上使用合成验证数据，不代表实际库存，也不构成交期承诺。"] : [])])].join("\n")
      : [...new Set([...facts, "本次依据记录没有可核对的需求量、可用量和缺口明细，无法用这份记录复核结论。请重新计算并核对数据来源。"])].join("\n"),
  };
}
