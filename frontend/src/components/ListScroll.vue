<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";

const viewport = ref<HTMLElement | null>(null);
const overflow = ref(false);
const thumbH = ref(32);
const thumbTop = ref(0);
let observer: ResizeObserver | null = null;

function sync() {
  const el = viewport.value;
  if (!el) return;
  const extra = el.scrollHeight - el.clientHeight;
  overflow.value = extra > 1;
  const track = Math.max(el.clientHeight - 44, 32);
  thumbH.value = Math.max(32, Math.round((el.clientHeight / Math.max(el.scrollHeight, 1)) * track));
  const maxTop = Math.max(track - thumbH.value, 0);
  thumbTop.value = extra > 0 ? Math.round((el.scrollTop / extra) * maxTop) : 0;
}

function onTrack(event: PointerEvent) {
  const el = viewport.value;
  const track = event.currentTarget as HTMLElement;
  if (!el) return;
  track.setPointerCapture(event.pointerId);
  const move = (ev: PointerEvent) => {
    const rect = track.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (ev.clientY - rect.top - thumbH.value / 2) / Math.max(rect.height - thumbH.value, 1)));
    el.scrollTop = ratio * (el.scrollHeight - el.clientHeight);
    sync();
  };
  const stop = () => {
    track.removeEventListener("pointermove", move);
    track.removeEventListener("pointerup", stop);
  };
  track.addEventListener("pointermove", move);
  track.addEventListener("pointerup", stop);
  move(event);
}

onMounted(() => {
  sync();
  observer = new ResizeObserver(sync);
  if (viewport.value) observer.observe(viewport.value);
});
onBeforeUnmount(() => observer?.disconnect());

defineExpose({ viewport, sync });
</script>

<template>
  <div class="list-scroll-wrap">
    <div ref="viewport" class="list-scroll" @scroll="sync">
      <slot />
    </div>
    <div v-show="overflow" class="list-track" @pointerdown="onTrack">
      <i :style="{ height: thumbH + 'px', top: thumbTop + 'px' }"></i>
    </div>
  </div>
</template>
