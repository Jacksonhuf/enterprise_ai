import { reactive } from "vue";

export const liveAnnouncements = reactive({
  polite: "",
  assertive: "",
});

let politeGeneration = 0;
let assertiveGeneration = 0;

export function announcePolite(message: string): void {
  const value = message.trim();
  if (!value) return;
  const generation = ++politeGeneration;
  liveAnnouncements.polite = "";
  queueMicrotask(() => {
    if (generation === politeGeneration) liveAnnouncements.polite = value;
  });
}

export function announceAssertive(message: string): void {
  const value = message.trim();
  if (!value) return;
  const generation = ++assertiveGeneration;
  liveAnnouncements.assertive = "";
  queueMicrotask(() => {
    if (generation === assertiveGeneration) liveAnnouncements.assertive = value;
  });
}

export function clearAnnouncements(): void {
  politeGeneration++;
  assertiveGeneration++;
  liveAnnouncements.polite = "";
  liveAnnouncements.assertive = "";
}
