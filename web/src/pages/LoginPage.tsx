import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api, unwrap } from "../api/client";
import { CopyButton, ErrorBox, Field } from "../components/ui";
import { auth } from "../lib/auth";

export function LoginPage() {
  const [mode, setMode] = useState<"signin" | "register">("signin");

  return (
    <div className="login">
      <h1>dxforge</h1>
      <div className="tabs">
        <button className={mode === "signin" ? "active" : ""} onClick={() => setMode("signin")}>
          Sign in
        </button>
        <button className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>
          New tenant
        </button>
      </div>
      {mode === "signin" ? <SignIn /> : <Register />}
    </div>
  );
}

function SignIn() {
  const [key, setKey] = useState("");
  const signIn = useMutation({
    mutationFn: async () => {
      const token = key.trim();
      unwrap(await api.GET("/api/v1/projects", { headers: { authorization: `Bearer ${token}` } }));
      auth.set(token);
    },
  });

  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        signIn.mutate();
      }}
    >
      <Field label="API key">
        <input type="password" value={key} onChange={(e) => setKey(e.target.value)} autoFocus required />
      </Field>
      <ErrorBox error={signIn.error} />
      <button className="primary" disabled={signIn.isPending}>
        Sign in
      </button>
    </form>
  );
}

function Register() {
  const [name, setName] = useState("");
  const register = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/v1/tenants", { body: { name } })),
  });

  if (register.data) {
    const { api_key, id } = register.data;
    return (
      <div>
        <p>
          Tenant <strong>{register.data.name}</strong> created. This API key is shown only once. Store it somewhere
          safe.
        </p>
        <pre className="secret">{api_key}</pre>
        <div className="row">
          <CopyButton text={api_key} />
          <button className="primary" onClick={() => auth.set(api_key, id)}>
            Continue
          </button>
        </div>
      </div>
    );
  }

  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        register.mutate();
      }}
    >
      <Field label="Tenant name">
        <input value={name} onChange={(e) => setName(e.target.value)} autoFocus required />
      </Field>
      <ErrorBox error={register.error} />
      <button className="primary" disabled={register.isPending}>
        Create tenant
      </button>
    </form>
  );
}
