export type RuntimeEnvironmentTone = "validation" | "production" | "unknown";

const catalogLabels: Readonly<Record<string, string>> = {
  FG_VALIDATION: "验证目录",
  DE_BRIDGE: "D/E 桥接目录",
  ABC_A4: "A/B/C A4 目录",
  CONFIGURATION_INVALID: "目录配置无效",
};

function normalized(value: unknown) {
  return typeof value === "string" ? value.trim().toUpperCase() : "";
}

export function runtimeEnvironmentTone(mode: unknown): RuntimeEnvironmentTone {
  switch (normalized(mode)) {
    case "VALIDATION":
      return "validation";
    case "PRODUCTION":
      return "production";
    default:
      return "unknown";
  }
}

export function runtimeEnvironmentNotice(mode: unknown) {
  switch (runtimeEnvironmentTone(mode)) {
    case "validation":
      return "验证环境 · 非生产数据 · 数据时点以执行证据为准";
    case "production":
      return "生产环境 · 数据时点与范围以执行证据为准";
    default:
      return "运行环境未声明 · 请勿视为生产数据";
  }
}

export function catalogSourceLabel(source: unknown) {
  return catalogLabels[normalized(source)] || "目录来源未声明";
}
