const PIN_KEY = "cognara_recent_pins";

export function pinKey(appId: string, id: string) {
  return appId + ":" + id;
}

export function loadPins() {
  try {
    return new Set(JSON.parse(sessionStorage.getItem(PIN_KEY) || "[]") as string[]);
  } catch {
    return new Set<string>();
  }
}

export function savePins(pins: Set<string>) {
  sessionStorage.setItem(PIN_KEY, JSON.stringify([...pins]));
}
