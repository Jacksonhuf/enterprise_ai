export type ApplicationListView = "all" | "recent";

export function applicationListView(value: unknown): ApplicationListView {
  return value === "recent" ? "recent" : "all";
}
