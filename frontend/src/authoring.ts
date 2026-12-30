import { api, APIError, workbench } from "./api";

export async function authoring<T>(path: string, body: unknown): Promise<T> {
  return api<T>("/api/v1/cognitive/authoring" + path, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function saveDraft<T>(workbenchPath: string, workbenchBody: unknown, compatibility: () => Promise<T>, key?: string): Promise<T> {
  try {
    return await workbench<T>(workbenchPath, workbenchBody, key);
  } catch (error) {
    if (error instanceof APIError && error.status === 404) return compatibility();
    throw error;
  }
}

export function encodeFile(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] || "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
