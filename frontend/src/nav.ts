export type Role = "user" | "engineer" | "admin";

export interface NavItem {
  id: string;
  label: string;
  path: string;
  icon?: string;
  group?: string;
  build?: boolean;
}

export const assetItems: NavItem[] = [
  { id: "browse", label: "资产浏览", path: "/assets", icon: "browse" },
  { id: "ontology", label: "本体模型", path: "/assets/ontology", icon: "ontology", group: "业务语义" },
  { id: "terms", label: "业务术语", path: "/assets/terms", icon: "term", group: "业务运营" },
  { id: "metrics", label: "业务指标", path: "/assets/metrics", icon: "metric", group: "业务运营" },
  { id: "rules", label: "业务规则", path: "/assets/rules", icon: "rule", group: "业务运营" },
  { id: "processes", label: "流程与操作规范", path: "/assets/processes", icon: "process", group: "业务运营" },
  { id: "policies", label: "制度与业务知识", path: "/assets/policies", icon: "policy", group: "业务运营" },
  { id: "experiences", label: "业务经验", path: "/assets/experiences", icon: "experience", group: "推理与行动" },
  { id: "analysis", label: "分析方法与路径", path: "/assets/analysis", icon: "analysis", group: "推理与行动" },
  { id: "reasoning", label: "业务推理判断", path: "/assets/reasoning", icon: "reasoning", group: "推理与行动" },
  { id: "decisions", label: "决策逻辑与方法", path: "/assets/decisions", icon: "decision", group: "推理与行动" },
  { id: "actions", label: "业务行动知识", path: "/assets/actions", icon: "action", group: "推理与行动" },
];

export const dataItems: NavItem[] = [
  { id: "sources", label: "数据管理", path: "/data/sources" },
  { id: "mappings", label: "数据映射", path: "/data/mappings" },
];

export const devItems: NavItem[] = [
  { id: "apps", label: "应用开发", path: "/dev/apps", build: true },
  { id: "services", label: "服务开发", path: "/dev/services", build: true },
];

export const kindLabels: Record<string, string> = {
  ontology: "本体模型",
  terms: "业务术语",
  metrics: "业务指标",
  rules: "业务规则",
  processes: "流程与操作规范",
  policies: "制度与业务知识",
  experiences: "业务经验",
  analysis: "分析方法与路径",
  reasoning: "业务推理判断",
  decisions: "决策逻辑与方法",
  actions: "业务行动知识",
};

export const kindByCatalog: Record<string, string> = {
  B1_MODEL: "ontology",
  MODEL: "ontology",
  B2_TERM: "terms",
  TERM: "terms",
  B2_METRIC: "metrics",
  METRIC: "metrics",
  B2_RULE: "rules",
  RULE: "rules",
  B31_EXPERIENCE: "experiences",
  B32: "analysis",
  B33: "reasoning",
  B34: "decisions",
  B35: "actions",
  B32_METHOD: "analysis",
  B33_JUDGMENT: "reasoning",
  B34_DECISION: "decisions",
  B35_ACTION: "actions",
  PROCESS: "processes",
  POLICY: "policies",
  C1_RESOURCE: "data",
  A5_MAPPING: "mapping",
};

export const kindCodes: Record<string, string> = {
  ontology: "B1_MODEL",
  terms: "B2_TERM",
  metrics: "B2_METRIC",
  rules: "B2_RULE",
  processes: "PROCESS",
  policies: "POLICY",
  experiences: "B31_EXPERIENCE",
  analysis: "B32_METHOD",
  reasoning: "B33_JUDGMENT",
  decisions: "B34_DECISION",
  actions: "B35_ACTION",
};

export function canBuild(role: string | undefined) {
  return role === "engineer" || role === "admin";
}

export function visibleItems(items: NavItem[], role: string | undefined) {
  return items.filter((item) => !item.build || canBuild(role));
}

export function lifecycleLabel(status: string | undefined) {
  switch (status) {
    case "EFFECTIVE":
    case "ACTIVE":
    case "已生效":
      return "已生效";
    case "REGISTERED":
      return "已登记";
    case "PENDING":
    case "DRAFT":
    case "待生效":
      return "待生效";
    case "INACTIVE":
    case "RETIRED":
    case "已失效":
      return "已失效";
    default:
      return status?.trim() ? status : "—";
  }
}

export function browseGroup(kind: string) {
  if (kind === "ontology") return "semantic";
  if (["terms", "metrics", "rules", "processes", "policies"].includes(kind)) return "operations";
  if (["experiences", "analysis", "reasoning", "decisions", "actions"].includes(kind)) return "reasoning";
  return "other";
}

export function kindFitsGroup(kind: string, group: string) {
  if (!kind || !group || group === "all") return true;
  return browseGroup(kind) === group;
}

// Must match the narrow-screen media query in styles.css.
export const NARROW_SHELL_QUERY = "(max-width: 960px)";

export function shellSection(path: string) {
  if (path.startsWith("/assets")) return "assets";
  if (path.startsWith("/data")) return "data";
  if (path.startsWith("/dev")) return "dev";
  if (path.startsWith("/chat") || path.startsWith("/recent")) return "recent";
  if (path.startsWith("/settings")) return "settings";
  return "chat";
}

// Submenus appear only inside their section, so entering one keeps the drawer open.
export function keepsDrawerOpen(from: string, to: string, primary: boolean) {
  const target = shellSection(to);
  return primary && ["assets", "data", "dev"].includes(target) && target !== shellSection(from);
}
