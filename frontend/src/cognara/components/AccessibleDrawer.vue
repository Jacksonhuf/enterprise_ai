<template>
  <t-drawer
    v-if="visible"
    :visible="true"
    :close-btn="closeButton"
    :data-cognara-drawer-id="drawerId"
    v-bind="$attrs"
    :style="drawerStyle"
    @update:visible="onVisibleChange"
  ><slot /></t-drawer>
</template>

<script setup lang="ts">
import { Drawer as TDrawer } from "tdesign-vue-next/es/drawer";
import {
  computed,
  getCurrentInstance,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useAttrs,
  watch,
} from "vue";
import { wrappedFocusIndex } from "../dialogFocus";
import { labelNativeFormControls } from "../formLabels";

defineOptions({ inheritAttrs: false });
const props = defineProps<{ visible: boolean; label: string; initialFocusSelector?: string }>();
const emit = defineEmits<{ "update:visible": [value: boolean] }>();
const instance = getCurrentInstance();
const attrs = useAttrs();
const closeButton = computed<string | boolean | ((...args: any[]) => any)>(() => {
  const value = attrs.closeBtn;
  if (typeof value === "string" || typeof value === "boolean") return value;
  if (typeof value === "function") return value as (...args: any[]) => any;
  return true;
});
const drawerStyle = computed(() => [{ maxWidth: "100vw" }, attrs.style]);
const drawerId = `accessible-drawer-${instance?.uid ?? 0}`;
let previousFocus: HTMLElement | null = null;
let observer: MutationObserver | null = null;
let listening = false;
let scheduled = false;
let initialFocusPending = false;
const root = ref<HTMLElement | null>(null);

function findRoot() {
  const current = document.querySelector<HTMLElement>(
    `[data-cognara-drawer-id="${drawerId}"]`,
  );
  if (current !== root.value) root.value = current;
  return current;
}

function focusables() {
  const drawer = findRoot();
  if (!drawer) return [];
  return [...drawer.querySelectorAll<HTMLElement>(
    'button:not(:disabled), [href], input:not(:disabled), textarea:not(:disabled), select:not(:disabled), [tabindex]:not([tabindex="-1"])',
  )].filter(element => {
    const style = getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
  });
}

function initialFocusTarget(drawer: HTMLElement | null) {
  if (!drawer) return undefined;
  if (props.initialFocusSelector) {
    const preferred = drawer.querySelector<HTMLElement>(props.initialFocusSelector);
    if (
      preferred &&
      !(preferred as HTMLButtonElement | HTMLInputElement).disabled &&
      preferred.getAttribute("aria-disabled") !== "true"
    ) {
      return preferred;
    }
  }
  return focusables()[0];
}

function applyInitialFocus(drawer: HTMLElement | null) {
  if (!initialFocusPending || !drawer) return false;
  const first = initialFocusTarget(drawer);
  if (!first) return false;
  first.focus();
  if (document.activeElement === first || first.contains(document.activeElement)) {
    initialFocusPending = false;
    return true;
  }
  return false;
}

function enhance() {
  const drawer = findRoot();
  if (!drawer) return;
  drawer.setAttribute("role", "dialog");
  drawer.setAttribute("aria-modal", "true");
  drawer.setAttribute("aria-label", props.label);
  drawer.tabIndex = -1;
  labelNativeFormControls(drawer);
  const close = drawer.querySelector<HTMLElement>(".t-drawer__close-btn");
  if (close) {
    close.setAttribute("role", "button");
    close.setAttribute("aria-label", `关闭${props.label}`);
    close.setAttribute("data-cognara-drawer-close", "true");
    close.tabIndex = 0;
  }
  applyInitialFocus(drawer);
}

function scheduleEnhance() {
  if (scheduled) return;
  scheduled = true;
  queueMicrotask(() => {
    scheduled = false;
    enhance();
  });
}

function focusInitial() {
  void nextTick(() => {
    void requestAnimationFrame(() => {
      if (!props.visible) return;
      if (applyInitialFocus(findRoot())) return;
      // TDesign teleports asynchronously; keep pending for MutationObserver retries.
      if (initialFocusPending) findRoot()?.focus();
    });
  });
}

function onKeydown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null;
  if (
    target?.matches('[data-cognara-drawer-close="true"]') &&
    (event.key === "Enter" || event.key === " ")
  ) {
    event.preventDefault();
    target.click();
    return;
  }
  if (event.key !== "Tab" || !props.visible) return;
  const items = focusables();
  if (!items.length) {
    event.preventDefault();
    findRoot()?.focus();
    return;
  }
  const active = items.indexOf(document.activeElement as HTMLElement);
  const next = wrappedFocusIndex(active, items.length, event.shiftKey);
  if (
    next >= 0 &&
    (active === -1 ||
      (event.shiftKey && active === 0) ||
      (!event.shiftKey && active === items.length - 1))
  ) {
    event.preventDefault();
    items[next]?.focus();
  }
}

function startListening() {
  if (listening) return;
  listening = true;
  document.addEventListener("keydown", onKeydown, true);
  observer = new MutationObserver(scheduleEnhance);
  observer.observe(document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class", "style"],
  });
}

function stopListening() {
  if (!listening) return;
  listening = false;
  document.removeEventListener("keydown", onKeydown, true);
  observer?.disconnect();
  observer = null;
  root.value = null;
}

function onVisibleChange(value: boolean) {
  emit("update:visible", value);
}

watch(
  () => props.visible,
  visible => {
    // Capture the opener synchronously before any child focus moves.
    if (visible) {
      initialFocusPending = true;
      previousFocus = document.activeElement as HTMLElement | null;
    }
  },
);
watch(
  () => props.visible,
  async visible => {
    if (visible) {
      await nextTick();
      startListening();
      scheduleEnhance();
      focusInitial();
    } else {
      initialFocusPending = false;
      stopListening();
      const restore = previousFocus;
      const drawer = findRoot();
      previousFocus = null;
      await nextTick();
      // Restore immediately after unmount; deferred rAF races smoke/focus assertions.
      // Skip restore targets that lived inside the drawer (they are unmounted).
      if (restore?.isConnected && !drawer?.contains(restore)) {
        restore.focus();
      }
    }
  },
);

onMounted(() => {
  if (!props.visible) return;
  startListening();
  scheduleEnhance();
  focusInitial();
});

onBeforeUnmount(() => {
  stopListening();
  previousFocus = null;
});
</script>
