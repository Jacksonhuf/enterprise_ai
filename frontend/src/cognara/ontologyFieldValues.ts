export type FieldValuePreview = { values: string[]; total: number; truncated: boolean; changed_indices?: number[] };

export function fieldValueRows(preview: FieldValuePreview, onlyChanges: boolean) {
  const { values, changed_indices: indices, truncated } = preview;
  const canFilter = onlyChanges && !truncated && indices !== undefined;
  return values.flatMap((value, index) => {
    const changed = indices?.includes(index) ?? false;
    return canFilter && !changed ? [] : [{ value, index, changed }];
  });
}
