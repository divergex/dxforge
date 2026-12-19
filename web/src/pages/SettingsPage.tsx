import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api, unwrap } from "../api/client";
import { CopyButton, ErrorBox, Field } from "../components/ui";
import { auth } from "../lib/auth";

export function SettingsPage() {
  return (
    <>
      <h2>Settings</h2>
      <RotateKey />
      <Credentials />
    </>
  );
}

function RotateKey() {
  const [tenantId, setTenantId] = useState(auth.getTenantId() ?? "");
  const rotate = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/tenants/{tenant_id}/rotate-key", { params: { path: { tenant_id: tenantId.trim() } } })),
    onSuccess: (tenant) => auth.set(tenant.api_key, tenant.id),
  });

  return (
    <section>
      <h3>API key</h3>
      {rotate.data ? (
        <>
          <pre className="secret">{rotate.data.api_key}</pre>
          <CopyButton text={rotate.data.api_key} />
        </>
      ) : (
        <form
          className="form"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            if (confirm("Rotate the API key? The current key stops working.")) rotate.mutate();
          }}
        >
          <Field label="Tenant ID">
            <input value={tenantId} onChange={(e) => setTenantId(e.target.value)} required />
          </Field>
          <ErrorBox error={rotate.error} />
          <button className="danger" disabled={rotate.isPending}>
            Rotate key
          </button>
        </form>
      )}
    </section>
  );
}

function Credentials() {
  const [name, setName] = useState("");
  const [privateKey, setPrivateKey] = useState("");
  const create = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/v1/credentials", { body: { name, private_key: privateKey } })),
    onSuccess: () => {
      setName("");
      setPrivateKey("");
    },
  });

  return (
    <section>
      <h3>Git credentials</h3>
      {create.data && (
        <p>
          Created <strong>{create.data.name}</strong>: <code>{create.data.id}</code> <CopyButton text={create.data.id} />
        </p>
      )}
      <form
        className="form"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          create.mutate();
        }}
      >
        <Field label="Name">
          <input value={name} onChange={(e) => setName(e.target.value)} required />
        </Field>
        <Field label="Private key">
          <textarea rows={6} value={privateKey} onChange={(e) => setPrivateKey(e.target.value)} required />
        </Field>
        <ErrorBox error={create.error} />
        <button className="primary" disabled={create.isPending}>
          Add credential
        </button>
      </form>
    </section>
  );
}
