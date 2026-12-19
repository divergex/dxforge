import { useSyncExternalStore } from "react";

const KEY = "dxforge.apiKey";
const TENANT = "dxforge.tenantId";

const listeners = new Set<() => void>();
const emit = () => listeners.forEach((listener) => listener());

export const auth = {
  getKey: () => sessionStorage.getItem(KEY),
  getTenantId: () => sessionStorage.getItem(TENANT),
  set(key: string, tenantId?: string) {
    sessionStorage.setItem(KEY, key);
    if (tenantId) sessionStorage.setItem(TENANT, tenantId);
    emit();
  },
  clear() {
    sessionStorage.removeItem(KEY);
    sessionStorage.removeItem(TENANT);
    emit();
  },
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};

export function useApiKey(): string | null {
  return useSyncExternalStore(auth.subscribe, auth.getKey);
}
