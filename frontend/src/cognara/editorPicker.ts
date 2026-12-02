import { APIError, formatAPIError, isFailClosedStatus } from "./api";

export type PickerKind = "assets" | "services";
export type PickerEmptyKind = "filtered" | "catalog" | "denied" | "error";
export type PickerEmptyAction = "clear-filter" | "retry" | null;

export interface PickerEmptyPresentation {
  kind: PickerEmptyKind;
  title: string;
  description: string;
  action: PickerEmptyAction;
}

export function filterPickerRows<T extends { name: string; description: string }>(
  rows: T[],
  query: string,
): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return rows;
  return rows.filter((row) =>
    (row.name + row.description).toLowerCase().includes(needle),
  );
}

export function classifyPickerFailure(error: unknown): {
  denied: boolean;
  retryable: boolean;
  message: string;
} {
  const message = formatAPIError(error);
  if (isFailClosedStatus(error)) {
    return { denied: true, retryable: false, message };
  }
  const status = error instanceof APIError ? error.status : 0;
  return {
    denied: false,
    retryable: status === 0 || status === 429 || status >= 500,
    message,
  };
}

export function pickerEmptyPresentation(input: {
  loading: boolean;
  denied: boolean;
  error: string;
  query: string;
  rowCount: number;
}): PickerEmptyPresentation | null {
  if (input.loading) return null;
  if (input.denied) {
    return {
      kind: "denied",
      title: "无权发现可选项",
      description:
        input.error.trim() ||
        "当前身份无法发现可引用的目录内容；请联系企业管理员开通构建权限。",
      action: null,
    };
  }
  if (input.error.trim()) {
    return {
      kind: "error",
      title: "目录加载失败",
      description: input.error,
      action: "retry",
    };
  }
  if (input.rowCount > 0) return null;
  if (input.query.trim()) {
    return {
      kind: "filtered",
      title: "没有匹配的可选项",
      description: "清除筛选条件后可恢复当前有权发现的完整目录。",
      action: "clear-filter",
    };
  }
  return {
    kind: "catalog",
    title: "暂无可选内容",
    description: "当前目录没有返回可引用的内容，可重新加载后再试。",
    action: "retry",
  };
}
