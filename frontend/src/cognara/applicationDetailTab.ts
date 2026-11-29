export type ApplicationDetailTab = "overview" | "releases";

export function applicationDetailTab(value: unknown): ApplicationDetailTab {
  return value === "releases" ? "releases" : "overview";
}
