export const comparisonExportLimit = 5000;

type ExportPage<T> = {
  baseline_digest: string;
  target_digest: string;
  matched_count: number;
  next_offset: number | null;
  items: T[];
};

export async function collectComparisonExport<T, Page extends ExportPage<T>>(
  read: (offset: number) => Promise<Page>,
) {
  const first = await read(0);
  const count = first.matched_count;
  if (!Number.isInteger(count) || count < 0 || count > comparisonExportLimit)
    throw new Error("筛选结果超出导出范围，请缩小范围后重试。");
  const items: T[] = [];
  let page = first;
  for (;;) {
    if (page.baseline_digest !== first.baseline_digest || page.target_digest !== first.target_digest ||
        page.matched_count !== count || items.length + page.items.length > count)
      throw new Error("对比结果发生变化，请重新查询后导出。");
    items.push(...page.items);
    if (page.next_offset === null) {
      if (items.length !== count) throw new Error("导出结果不完整，请重试。");
      return { ...first, items, next_offset: null };
    }
    if (!page.items.length || page.next_offset !== items.length || items.length >= count)
      throw new Error("导出结果不完整，请重试。");
    page = await read(page.next_offset);
  }
}
