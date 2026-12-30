import { ref } from "vue";

export function useListScroll() {
  const list = ref<{ viewport: HTMLElement | null } | null>(null);

  function node() {
    return list.value?.viewport || null;
  }

  function top() {
    const el = node();
    if (el) el.scrollTop = 0;
  }

  function bottom() {
    const el = node();
    if (el) el.scrollTop = el.scrollHeight;
  }

  return { list, node, top, bottom };
}
