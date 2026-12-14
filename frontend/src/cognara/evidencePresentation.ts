export interface EvidenceDependency {
  type: string;
  id: string;
  version: string;
}

export interface EvidenceResponseShape {
  execution_id: string;
  status: "SUCCESS" | "EMPTY" | "PARTIAL" | "FAILED";
  actual_dependencies: EvidenceDependency[];
  source_references: Record<string, unknown>[];
  calculation_basis: Record<string, unknown>;
  redactions: string[];
  business_evidence?: {
    contract?: string;
    flow?: { business_step?: string; what?: string; why?: string; result?: string }[];
  };
}

export interface EvidenceField {
  label: string;
  value: string;
}

const labels: Record<string, string> = {
  source: "来源",
  package: "来源包",
  as_of: "业务时点",
  commit: "版本标识",
  order: "业务对象",
  formula: "计算口径",
  result_digest: "结果摘要",
  steps: "计算步骤",
  rules_applied: "应用规则",
};

const statuses: Record<
  EvidenceResponseShape["status"],
  { label: string; tone: "success" | "warning" | "danger" | "default" }
> = {
  SUCCESS: { label: "成功", tone: "success" },
  EMPTY: { label: "无数据", tone: "default" },
  PARTIAL: { label: "部分完成", tone: "warning" },
  FAILED: { label: "失败", tone: "danger" },
};

function text(value: unknown): string {
  if (value == null || value === "") return "未提供";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean")
    return String(value);
  if (Array.isArray(value)) {
    const values = value.map(text).filter(Boolean);
    return values.length ? values.join("；") : "未提供";
  }
  if (typeof value === "object") {
    try {
      const serialized = JSON.stringify(value);
      return serialized.length > 1200
        ? serialized.slice(0, 1200) + "…"
        : serialized;
    } catch {
      return "无法展示";
    }
  }
  return "无法展示";
}

function fields(
  value: Record<string, unknown> | null | undefined,
  omitted: string[] = [],
): EvidenceField[] {
  if (!value || typeof value !== "object" || Array.isArray(value)) return [];
  return Object.entries(value)
    .filter(([key]) => !omitted.includes(key))
    .map(([key, fieldValue]) => ({
      label: labels[key] || key,
      value: text(fieldValue),
    }));
}

export function evidencePresentation(value: unknown) {
  const evidence =
    value && typeof value === "object"
      ? (value as Partial<EvidenceResponseShape>)
      : {};
  const status =
    typeof evidence.status === "string" && evidence.status in statuses
      ? statuses[evidence.status as EvidenceResponseShape["status"]]
      : { label: "状态未知", tone: "warning" as const };
  const dependencies = Array.isArray(evidence.actual_dependencies)
    ? evidence.actual_dependencies
        .filter(
          (item): item is EvidenceDependency =>
            Boolean(item) && typeof item === "object",
        )
        .map((item) => ({
          type: text(item.type),
          id: text(item.id),
          version: text(item.version),
        }))
    : [];
  const sourceReferences = Array.isArray(evidence.source_references)
    ? evidence.source_references
    : [];
  const sources = sourceReferences
    .flatMap((source, index) => {
        const rows = fields(source);
        return rows.length
          ? rows.map((row) => ({
              ...row,
              label:
                sourceReferences.length > 1
                  ? `来源 ${index + 1} · ${row.label}`
                  : row.label,
            }))
          : [];
      });
  const calculationFields = fields(evidence.calculation_basis, [
    "formula",
    "limitations",
  ]);
  const limitations = Array.isArray(evidence.calculation_basis?.limitations)
    ? evidence.calculation_basis.limitations
        .map(text)
        .filter((item) => item !== "未提供")
    : [];
  const redactions = Array.isArray(evidence.redactions)
    ? evidence.redactions.map(text).filter((item) => item !== "未提供")
    : [];
  return {
    executionId:
      typeof evidence.execution_id === "string" && evidence.execution_id
        ? evidence.execution_id
        : "未提供",
    status: status.label,
    statusTone: status.tone,
    formula: text(evidence.calculation_basis?.formula),
    dependencies,
    sources,
    calculationFields,
    limitations,
    redactions,
  };
}
