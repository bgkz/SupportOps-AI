export const API_URL = import.meta.env.VITE_BACKEND_URL ?? "/api";

export async function api(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`${API_URL}${path}`, { ...init, credentials: "include" });
  if (response.status === 204) return null;
  const data = await response.json();
  if (!response.ok) {
    const detail = data?.detail;
    const message = typeof detail === "string" ? detail
      : Array.isArray(detail) ? detail.map((item: { msg: string }) => item.msg).join(" | ")
      : "Die Anfrage konnte nicht verarbeitet werden.";
    throw new Error(response.status === 401 ? "Sitzung abgelaufen. Bitte erneut anmelden oder die Demo neu starten." : message);
  }
  return data;
}

export function post(path: string, body?: unknown) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
}

export function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Verbindung fehlgeschlagen. Bitte erneut versuchen.";
}
