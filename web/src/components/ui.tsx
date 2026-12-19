import type { ReactNode } from "react";

import { errorMessage } from "../api/client";

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return <div className="error">{errorMessage(error)}</div>;
}

export function Status({ value }: { value: string }) {
  return <span className={`status status-${value}`}>{value}</span>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

export function Loading({ query }: { query: { isPending: boolean; error: unknown } }) {
  if (query.error) return <ErrorBox error={query.error} />;
  return query.isPending ? <p className="empty">Loading...</p> : null;
}

export function CopyButton({ text }: { text: string }) {
  return (
    <button type="button" onClick={() => void navigator.clipboard.writeText(text)}>
      Copy
    </button>
  );
}
