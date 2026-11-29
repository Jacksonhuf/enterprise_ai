<template>
  <div :id="hostId" ref="host" @keydown="onKeydown">
    <t-dialog
      :visible="visible"
      :attach="'#' + hostId"
      :lazy="true"
      :destroy-on-close="true"
      v-bind="$attrs"
      @update:visible="onVisibleChange"
      @closed="onClosed"
    ><slot /></t-dialog>
  </div>
</template>

<script setup lang="ts">
import { Dialog as TDialog } from "tdesign-vue-next/es/dialog";
import {
  getCurrentInstance,
  nextTick,
  onBeforeUnmount,
  onBeforeUpdate,
  onMounted,
  onUpdated,
  ref,
  watch,
} from "vue";
import { wrappedFocusIndex } from "../dialogFocus";
import { labelNativeFormControls } from "../formLabels";

defineOptions({ inheritAttrs: false });
const props = defineProps<{ visible: boolean; label: string }>();
const emit = defineEmits<{ "update:visible": [value: boolean] }>();
const instance = getCurrentInstance();
const uid = instance?.uid ?? 0;
const hostId = `accessible-dialog-host-${uid}`;
const returnMarker = `cognara-dialog-return-${uid}`;
const host = ref<HTMLElement | null>(null);
let previousFocus: HTMLElement | null = null;
let observer: MutationObserver | null = null;
let scheduled = false;
let initialFocusPending = false;
let lastVisible = props.visible;
let lastExternalFocus: HTMLElement | null = null;

function rememberElement(element: HTMLElement) {
  lastExternalFocus?.removeAttribute("data-cognara-dialog-return");
  lastExternalFocus = element;
  element.setAttribute("data-cognara-dialog-return", returnMarker);
}

function card() {
  return host.value?.querySelector<HTMLElement>(".t-dialog") ?? null;
}

function enhance() {
  const dialog = card();
  if (!dialog) return;
  const header = dialog.querySelector<HTMLElement>(
    ".t-dialog__header-content, .t-dialog__header",
  );
  const titleId = `accessible-dialog-title-${uid}`;
  if (header) header.id = titleId;
  dialog.setAttribute("role", "dialog");
  dialog.setAttribute("aria-modal", "true");
  if (header) dialog.setAttribute("aria-labelledby", titleId);
  else dialog.setAttribute("aria-label", props.label);
  dialog.tabIndex = -1;
  labelNativeFormControls(dialog);
  const close = dialog.querySelector<HTMLElement>(".t-dialog__close");
  if (close) {
    close.setAttribute("role", "button");
    close.setAttribute("aria-label", `关闭${props.label}`);
    close.setAttribute("data-cognara-dialog-close", "true");
    close.tabIndex = 0;
  }
  if (initialFocusPending) {
    const first = focusables()[0];
    if (first) {
      initialFocusPending = false;
      first.focus();
    }
  }
}

function scheduleEnhance() {
  if (scheduled) return;
  scheduled = true;
  queueMicrotask(() => {
    scheduled = false;
    enhance();
  });
}

function focusables() {
  const dialog = card();
  if (!dialog) return [];
  return [...dialog.querySelectorAll<HTMLElement>(
    'button:not(:disabled), [href], input:not(:disabled), textarea:not(:disabled), select:not(:disabled), [tabindex]:not([tabindex="-1"])',
  )].filter(element => {
    const style = getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
  });
}

function onKeydown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null;
  if (
    target?.matches('[data-cognara-dialog-close="true"]') &&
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
    card()?.focus();
    return;
  }
  const active = items.indexOf(document.activeElement as HTMLElement);
  const next = wrappedFocusIndex(active, items.length, event.shiftKey);
  if (next < 0) return;
  const focusTarget = items[next];
  if (
    active === -1 ||
    (event.shiftKey && active === 0) ||
    (!event.shiftKey && active === items.length - 1)
  ) {
    event.preventDefault();
    focusTarget.focus();
  }
}

function onVisibleChange(value: boolean) {
  emit("update:visible", value);
}

function rememberExternalFocus(event: FocusEvent) {
  if (props.visible) return;
  const target = event.target;
  if (!(target instanceof HTMLElement) || card()?.contains(target)) return;
  rememberElement(target);
}

function restoreReturnFocus() {
  if (!previousFocus) return;
  const restore = previousFocus.isConnected
    ? previousFocus
    : document.querySelector<HTMLElement>(
        `[data-cognara-dialog-return="${returnMarker}"]`,
      );
  previousFocus = null;
  if (!restore?.isConnected) return;
  requestAnimationFrame(() => {
    if (!restore.isConnected) return;
    restore.focus();
    restore.removeAttribute("data-cognara-dialog-return");
  });
}

function onClosed() {
  restoreReturnFocus();
}

watch(
  () => props.visible,
  async visible => {
    if (visible) {
      initialFocusPending = true;
      previousFocus =
        (lastExternalFocus?.isConnected ? lastExternalFocus : null) ??
        (document.activeElement as HTMLElement | null);
      await nextTick();
      enhance();
      const first = focusables()[0];
      if (first) {
        initialFocusPending = false;
        first.focus();
      } else {
        card()?.focus();
      }
    } else {
      lastVisible = false;
      initialFocusPending = false;
    }
  },
);

onBeforeUpdate(() => {
  if (props.visible && !lastVisible) {
    const active = document.activeElement;
    if (
      active instanceof HTMLElement &&
      active !== document.body &&
      active !== document.documentElement &&
      !card()?.contains(active)
    ) {
      rememberElement(active);
    }
  }
  lastVisible = props.visible;
});

onMounted(() => {
  document.addEventListener("focusin", rememberExternalFocus, true);
  scheduleEnhance();
  if (!host.value) return;
  observer = new MutationObserver(scheduleEnhance);
  observer.observe(host.value, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class", "style"],
  });
});
onUpdated(scheduleEnhance);
onBeforeUnmount(() => {
  document.removeEventListener("focusin", rememberExternalFocus, true);
  observer?.disconnect();
});
</script>
