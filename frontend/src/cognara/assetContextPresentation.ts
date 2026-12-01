/** Present F/G-projected A4 asset context fields for the catalog detail drawer. */

/** True when a context fetch was cancelled by navigation or disposal. */
export function isAssetContextAbort(error: unknown): boolean {
  return (
    !!error &&
    typeof error === "object" &&
    "name" in error &&
    (error as { name?: string }).name === "AbortError"
  );
}

export type AssetContextDetail = {
  data_source?: string;
  resolved_version?: string;
  mapping_version?: string;
  package_digest?: string;
  activation_revision?: string | number | null;
  execution_readiness?: string;
  execution_status?: string;
  evidence_id?: string;
  exact_reference?: Record<string, unknown> | null;
  items?: Array<{
    execution_status?: string;
    activation_revision?: string | number | null;
    resolved_version?: string;
  }>;
};

export type AssetContextRow = {
  key: string;
  label: string;
  value: string;
};

function firstItem(detail: AssetContextDetail | null | undefined) {
  const items = detail?.items;
  return Array.isArray(items) && items.length > 0 ? items[0] : undefined;
}

function digestPreview(digest: string): string {
  const trimmed = digest.trim();
  if (trimmed.length <= 16) return trimmed;
  return `${trimmed.slice(0, 12)}…`;
}

function revisionText(value: string | number | null | undefined): string | null {
  if (value == null || value === "") return null;
  return String(value);
}

function exactReferenceText(
  exact: Record<string, unknown> | null | undefined,
): string | null {
  if (!exact || typeof exact !== "object") return null;
  const parts: string[] = [];
  const packageVersion = exact.package_version;
  if (typeof packageVersion === "string" && packageVersion.trim()) {
    parts.push(packageVersion.trim());
  }
  const activation = revisionText(
    exact.activation_revision as string | number | null | undefined,
  );
  if (activation) parts.push(`rev ${activation}`);
  const digest =
    typeof exact.package_digest === "string" ? exact.package_digest.trim() : "";
  if (digest) parts.push(digestPreview(digest));
  if (parts.length === 0) return null;
  return parts.join(" · ");
}

/** Rows shown under asset context; omit empty optional fields. */
export function assetContextRows(
  detail: AssetContextDetail | null | undefined,
): AssetContextRow[] {
  if (!detail || typeof detail !== "object") return [];
  const item = firstItem(detail);
  const rows: AssetContextRow[] = [];

  const readiness = detail.execution_readiness?.trim();
  rows.push({
    key: "execution_readiness",
    label: "执行就绪",
    value: readiness || "未评估",
  });

  const status =
    detail.execution_status?.trim() || item?.execution_status?.trim() || "";
  if (status) {
    rows.push({ key: "execution_status", label: "A4 执行上下文", value: status });
  }

  const resolved =
    detail.resolved_version?.trim() || item?.resolved_version?.trim() || "";
  if (resolved) {
    rows.push({ key: "resolved_version", label: "解析版本", value: resolved });
  }

  const mapping = detail.mapping_version?.trim() || "";
  if (mapping) {
    rows.push({ key: "mapping_version", label: "专业模型标签", value: mapping });
  }

  const digest = detail.package_digest?.trim() || "";
  if (digest) {
    rows.push({
      key: "package_digest",
      label: "包摘要",
      value: digestPreview(digest),
    });
  }

  const activation = revisionText(
    detail.activation_revision ?? item?.activation_revision,
  );
  if (activation) {
    rows.push({
      key: "activation_revision",
      label: "激活修订",
      value: activation,
    });
  }

  const exact = exactReferenceText(detail.exact_reference);
  if (exact) {
    rows.push({ key: "exact_reference", label: "精确引用", value: exact });
  }

  if (detail.evidence_id?.trim()) {
    rows.push({
      key: "evidence_id",
      label: "兼容证据",
      value: detail.evidence_id.trim(),
    });
  }

  if (detail.data_source?.trim()) {
    rows.push({
      key: "data_source",
      label: "上下文来源",
      value: detail.data_source.trim(),
    });
  }

  return rows;
}
