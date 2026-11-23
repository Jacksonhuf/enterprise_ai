/** Format asset picker / tag secondary text for ABC or D/E catalog rows. */
export function assetCatalogMeta(asset: {
  summary?: string;
  data_source?: string;
  lifecycle_revision?: string | number | null;
}): string {
  const parts: string[] = [];
  if (asset.summary) parts.push(asset.summary);
  if (asset.data_source) parts.push(String(asset.data_source));
  if (asset.lifecycle_revision != null && asset.lifecycle_revision !== "") {
    parts.push(`修订 ${asset.lifecycle_revision}`);
  }
  return parts.join(" · ");
}

export function assetTagLabel(
  assetId: string,
  assets: Array<{
    asset_id: string;
    name?: string;
    data_source?: string;
    lifecycle_revision?: string | number | null;
  }>,
  fallbackNames: Record<string, string> = {},
): string {
  const hit = assets.find((x) => x.asset_id === assetId);
  const name = hit?.name || fallbackNames[assetId] || assetId;
  if (!hit) return name;
  const bits: string[] = [name];
  if (hit.data_source) bits.push(hit.data_source);
  if (hit.lifecycle_revision != null && hit.lifecycle_revision !== "") {
    bits.push(`r${hit.lifecycle_revision}`);
  }
  return bits.join(" · ");
}
