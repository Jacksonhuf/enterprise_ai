<template>
  <div
    ref="host"
    :class="$attrs.class"
    :style="$attrs.style"
    @keydown="onKeydown"
  >
    <t-tabs v-bind="tabAttrs"><slot /></t-tabs>
  </div>
</template>

<script setup lang="ts">
import { Tabs as TTabs } from "tdesign-vue-next/es/tabs";
import {
  getCurrentInstance,
  onBeforeUnmount,
  onMounted,
  onUpdated,
  ref,
  useAttrs,
  computed,
} from "vue";
import { nextTabIndex, panelTabIndex } from "../accessibleTabs";

defineOptions({ inheritAttrs: false });
const props = withDefaults(defineProps<{ label?: string; panelId?: string }>(), {
  label: "选项卡",
  panelId: "",
});
const instance = getCurrentInstance();
const attrs = useAttrs();
const uid = instance?.uid ?? 0;
const host = ref<HTMLElement | null>(null);
const tabAttrs = computed(() => {
  const { class: _class, style: _style, ...rest } = attrs;
  return rest;
});
let observer: MutationObserver | null = null;
let scheduled = false;

function scheduleEnhance() {
  if (scheduled) return;
  scheduled = true;
  queueMicrotask(() => {
    scheduled = false;
    enhance();
  });
}

function enhance() {
  const root = host.value?.querySelector<HTMLElement>(".t-tabs");
  if (!root) return;
  const nav = root.querySelector<HTMLElement>(".t-tabs__nav-wrap");
  nav?.setAttribute("role", "tablist");
  nav?.setAttribute("aria-label", props.label);
  nav?.setAttribute("aria-orientation", "horizontal");
  root.querySelector<HTMLElement>(".t-tabs__nav-bar")?.setAttribute("aria-hidden", "true");

  const tabs = [...root.querySelectorAll<HTMLElement>(".t-tabs__nav-item")];
  const panels = [...root.querySelectorAll<HTMLElement>(".t-tab-panel")];
  const externalPanel = props.panelId
    ? document.getElementById(props.panelId)
    : null;
  const activeIndex = Math.max(
    0,
    tabs.findIndex(tab => tab.classList.contains("t-is-active")),
  );
  tabs.forEach((tab, index) => {
    const tabId = `accessible-tab-${uid}-${index}`;
    const panelId = `accessible-tabpanel-${uid}-${index}`;
    const active = index === activeIndex;
    const disabled = tab.classList.contains("t-is-disabled");
    tab.id = tabId;
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(active));
    tab.setAttribute("aria-controls", externalPanel?.id || panelId);
    tab.setAttribute("aria-disabled", String(disabled));
    tab.tabIndex = active && !disabled ? 0 : -1;
  });
  if (externalPanel) {
    externalPanel.setAttribute("role", "tabpanel");
    externalPanel.setAttribute(
      "aria-labelledby",
      `accessible-tab-${uid}-${activeIndex}`,
    );
    externalPanel.tabIndex = 0;
    panels.forEach(panel => {
      panel.setAttribute("role", "presentation");
      panel.setAttribute("aria-hidden", "true");
      panel.removeAttribute("aria-labelledby");
      panel.tabIndex = -1;
    });
    return;
  }
  panels.forEach((panel, index) => {
    const tabIndex = panelTabIndex(index, panels.length, tabs.length, activeIndex);
    if (tabIndex < 0) return;
    panel.id = `accessible-tabpanel-${uid}-${tabIndex}`;
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", `accessible-tab-${uid}-${tabIndex}`);
    panel.tabIndex = 0;
  });
}

function onKeydown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null;
  const tab = target?.closest<HTMLElement>(".t-tabs__nav-item");
  if (!tab) return;
  const root = host.value?.querySelector<HTMLElement>(".t-tabs");
  if (!root) return;
  const tabs = [...root.querySelectorAll<HTMLElement>(".t-tabs__nav-item")];
  const current = tabs.indexOf(tab);
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    if (!tab.classList.contains("t-is-disabled")) tab.click();
    return;
  }
  const index = nextTabIndex(
    current,
    tabs.length,
    event.key,
    value => tabs[value]?.classList.contains("t-is-disabled") ?? true,
  );
  if (index === null) return;
  event.preventDefault();
  tabs[index]?.focus();
}

onMounted(() => {
  scheduleEnhance();
  if (!host.value) return;
  observer = new MutationObserver(scheduleEnhance);
  observer.observe(host.value, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class"],
  });
});
onUpdated(scheduleEnhance);
onBeforeUnmount(() => observer?.disconnect());
</script>
