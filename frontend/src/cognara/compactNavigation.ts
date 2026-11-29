export type CompactNavigationItem = {
  label: string;
  path: string;
  activePrefix: string;
  mark: string;
};

export function compactNavigationItems(
  canBuild: boolean,
  isAdmin: boolean,
): CompactNavigationItem[] {
  const items: CompactNavigationItem[] = [
    { label: "应用", path: "/apps", activePrefix: "/apps", mark: "应" },
  ];
  if (canBuild) {
    items.push(
      {
        label: "认知资产",
        path: "/assets",
        activePrefix: "/assets",
        mark: "资",
      },
      {
        label: "认知服务",
        path: "/services",
        activePrefix: "/services",
        mark: "服",
      },
      {
        label: "应用管理",
        path: "/build/apps",
        activePrefix: "/build/apps",
        mark: "构",
      },
    );
  }
  if (isAdmin) {
    items.push({
      label: "治理",
      path: "/governance/operations",
      activePrefix: "/governance",
      mark: "管",
    });
  }
  return items;
}

export function compactNavigationActive(
  currentPath: string,
  item: Pick<CompactNavigationItem, "activePrefix">,
): boolean {
  return (
    currentPath === item.activePrefix ||
    currentPath.startsWith(`${item.activePrefix}/`)
  );
}
