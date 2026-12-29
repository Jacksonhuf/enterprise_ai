export const reviewKinds = ["metrics", "rules", "experiences", "analysis", "reasoning", "decisions", "actions"];

export function isReviewKind(kind: string) {
  return reviewKinds.includes(kind);
}

export function publishBlocked(kind: string) {
  return kind === "processes" || kind === "policies";
}

export function termSaveError(input: { domain: string; objectId: string; source: string; name: string }) {
  if (!input.domain) return "请选择业务域。";
  if (!input.objectId) return "请选择相关对象。";
  if (!input.source || !input.name.trim()) return "业务术语的名称必须先选择相关对象，再绑定该对象、属性或已生效指标。";
  return "";
}

export function aliasError(name: string, aliases: string[], next: string) {
  const value = next.trim();
  if (!value) return "请填写别名。";
  if ([...value].length > 160) return "每个别名不超过 160 字。";
  if (aliases.length >= 32) return "最多 32 个别名。";
  if ([name, ...aliases].some((item) => item.toLowerCase() === value.toLowerCase())) return "请填写一个不重复的别名。";
  return "";
}

export function domainChoices(items: { domain: string }[]) {
  return [...new Set(items.map((item) => item.domain).filter((value) => value && value !== "—"))];
}

export function kindListSpec(kind: string) {
  if (kind === "terms") return { mid: "相关对象", extra: "责任人", midKey: "subject", extraKey: "owner" };
  if (kind === "metrics") return { mid: "统计主体", extra: "指标值来源", midKey: "subject", extraKey: "acquisition" };
  if (kind === "processes" || kind === "policies") return { mid: "内容摘要", extra: "责任人", midKey: "summary", extraKey: "owner" };
  return { mid: "业务对象", extra: "责任人", midKey: "subject", extraKey: "owner" };
}

export function kindIcon(kind: string) {
  if (kind === "terms") return "term";
  if (kind === "metrics") return "metric";
  if (kind === "rules") return "rule";
  if (kind === "processes") return "process";
  if (kind === "policies") return "policy";
  if (kind === "experiences") return "experience";
  if (kind === "analysis") return "analysis";
  if (kind === "reasoning") return "reasoning";
  if (kind === "decisions") return "decision";
  if (kind === "actions") return "action";
  if (kind === "ontology") return "ontology";
  return "browse";
}
