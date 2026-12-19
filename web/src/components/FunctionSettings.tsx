import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";

import { api, unwrap, type Schemas } from "../api/client";
import { useVersions } from "../api/hooks";
import { Empty, ErrorBox, Field, Loading } from "./ui";

type FunctionOut = Schemas["FunctionOut"];
type Declared = Schemas["SettingDeclaration"];

const asText = (value: unknown) =>
  Array.isArray(value) ? value.join(",") : value === null || value === undefined ? "" : String(value);

function typed(setting: Declared, raw: string): unknown {
  if (setting.type === "int" || setting.type === "float") return Number(raw);
  if (setting.type === "bool") return raw === "true";
  if (setting.type === "list[str]") return raw.split(",").map((item) => item.trim()).filter(Boolean);
  return raw;
}

export function FunctionSettings({ fn, onDone }: { fn: FunctionOut; onDone: () => void }) {
  const queryClient = useQueryClient();
  const versions = useVersions(fn.project_id);
  const [pick, setPick] = useState(fn.version_id);
  const [source, setSource] = useState({ versionId: fn.version_id, defaults: false });
  const [values, setValues] = useState<Record<string, string>>({});
  const [secrets, setSecrets] = useState<Record<string, string>>({});
  const [removed, setRemoved] = useState<string[]>([]);

  const settings = useQuery({
    queryKey: ["function-settings", fn.id, source.versionId],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/functions/{function_id}/settings", {
          params: { path: { function_id: fn.id }, query: { version_id: source.versionId } },
        }),
      ),
  });
  const data = settings.data;

  useEffect(() => {
    if (!data) return;
    setValues(
      Object.fromEntries(
        data.declared.filter((d) => !d.secret).map((d) => [d.name, asText(source.defaults ? d.default : data.values[d.name])]),
      ),
    );
    setSecrets({});
    setRemoved([]);
  }, [data, source.defaults]);

  const save = useMutation({
    mutationFn: async () => {
      const declared = data?.declared ?? [];
      const body: Schemas["FunctionSettingsIn"] = {
        values: Object.fromEntries(
          declared.filter((d) => !d.secret && values[d.name]).map((d) => [d.name, typed(d, values[d.name]!)]),
        ),
        secrets: {
          ...Object.fromEntries(removed.map((name) => [name, null])),
          ...Object.fromEntries(Object.entries(secrets).filter(([, secret]) => secret)),
        },
      };
      return unwrap(
        await api.PUT("/api/v1/functions/{function_id}/settings", { params: { path: { function_id: fn.id } }, body }),
      );
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["function-settings", fn.id] });
      onDone();
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <form onSubmit={submit}>
      <div className="row">
        <Field label="Load from the forge.toml of">
          <select value={pick} onChange={(event) => setPick(event.target.value)}>
            {versions.data?.map((version) => (
              <option key={version.id} value={version.id}>
                v{version.version_number}
                {version.id === fn.version_id ? " (current)" : ""}
              </option>
            ))}
          </select>
        </Field>
        <button type="button" onClick={() => setSource({ versionId: pick, defaults: true })}>
          Load
        </button>
      </div>
      <Loading query={settings} />
      {data?.declared.length === 0 && <Empty>This version declares no settings.</Empty>}
      {data?.declared.map((setting) =>
        setting.secret ? (
          <Field key={setting.name} label={`${setting.name}${setting.required ? " *" : ""}`}>
            <input
              type="password"
              autoComplete="off"
              value={secrets[setting.name] ?? ""}
              placeholder={data.secrets.includes(setting.name) ? "set, leave empty to keep" : "not set"}
              onChange={(event) => setSecrets({ ...secrets, [setting.name]: event.target.value })}
            />
            {data.secrets.includes(setting.name) && (
              <label>
                <input
                  type="checkbox"
                  checked={removed.includes(setting.name)}
                  onChange={(event) =>
                    setRemoved(event.target.checked ? [...removed, setting.name] : removed.filter((n) => n !== setting.name))
                  }
                />{" "}
                Remove
              </label>
            )}
            {setting.description && <small>{setting.description}</small>}
          </Field>
        ) : (
          <Field key={setting.name} label={`${setting.name}${setting.required ? " *" : ""}`}>
            {setting.choices || setting.type === "bool" ? (
              <select
                value={values[setting.name] ?? ""}
                onChange={(event) => setValues({ ...values, [setting.name]: event.target.value })}
              >
                <option value="">default{setting.default !== null ? ` (${asText(setting.default)})` : ""}</option>
                {(setting.choices ?? ["true", "false"]).map((choice) => (
                  <option key={choice}>{choice}</option>
                ))}
              </select>
            ) : (
              <input
                value={values[setting.name] ?? ""}
                placeholder={setting.default !== null ? asText(setting.default) : "required"}
                onChange={(event) => setValues({ ...values, [setting.name]: event.target.value })}
              />
            )}
            {setting.description && <small>{setting.description}</small>}
          </Field>
        ),
      )}
      <ErrorBox error={save.error} />
      <div className="row">
        <button className="primary" disabled={save.isPending || !data}>
          Save
        </button>
        <button type="button" onClick={onDone}>
          Cancel
        </button>
      </div>
    </form>
  );
}
