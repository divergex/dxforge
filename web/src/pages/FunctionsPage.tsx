import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api, unwrap, type Schemas } from "../api/client";
import { useFunctions, useProjects, useVersions } from "../api/hooks";
import { FunctionSettings } from "../components/FunctionSettings";
import { Empty, ErrorBox, Field, Loading } from "../components/ui";
import { joinArgs, splitArgs } from "../lib/args";
import { shortId } from "../lib/format";

type FunctionOut = Schemas["FunctionOut"];

export function FunctionsPage() {
  const functions = useFunctions();
  const projects = useProjects();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<string | "new" | null>(null);
  const [configuring, setConfiguring] = useState<string | null>(null);

  const remove = useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.DELETE("/api/v1/functions/{function_id}", { params: { path: { function_id: id } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["functions"] }),
  });

  const projectName = (id: string) => projects.data?.find((project) => project.id === id)?.name ?? shortId(id);

  return (
    <>
      <div className="head">
        <h2>Functions</h2>
        {editing === null && (
          <button className="primary" onClick={() => setEditing("new")}>
            New function
          </button>
        )}
      </div>
      <Loading query={functions} />
      <ErrorBox error={remove.error} />
      {editing === "new" && <FunctionForm onDone={() => setEditing(null)} />}
      {functions.data?.length === 0 && editing === null && <Empty>No functions yet.</Empty>}
      {functions.data && functions.data.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Project</th>
              <th>Command</th>
              <th>Timeouts</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {functions.data.map((fn) =>
              editing === fn.id ? (
                <tr key={fn.id}>
                  <td colSpan={5}>
                    <FunctionForm initial={fn} onDone={() => setEditing(null)} />
                  </td>
                </tr>
              ) : configuring === fn.id ? (
                <tr key={fn.id}>
                  <td colSpan={5}>
                    <FunctionSettings fn={fn} onDone={() => setConfiguring(null)} />
                  </td>
                </tr>
              ) : (
                <tr key={fn.id}>
                  <td>
                    {fn.name}
                    {fn.description && <small className="block">{fn.description}</small>}
                  </td>
                  <td>{projectName(fn.project_id)}</td>
                  <td>
                    <code>{joinArgs(fn.command)}</code>
                  </td>
                  <td>
                    <small className="block">hard: {fn.hard_timeout_seconds ?? "none"}s</small>
                    {fn.health_url && <small className="block">alive: {fn.alive_timeout_seconds}s</small>}
                  </td>
                  <td className="actions">
                    <button onClick={() => setConfiguring(fn.id)}>Settings</button>
                    <button onClick={() => setEditing(fn.id)}>Edit</button>
                    <button
                      className="danger"
                      disabled={remove.isPending}
                      onClick={() => confirm(`Delete function "${fn.name}"?`) && remove.mutate(fn.id)}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      )}
    </>
  );
}

function FunctionForm({ initial, onDone }: { initial?: FunctionOut; onDone: () => void }) {
  const projects = useProjects();
  const queryClient = useQueryClient();
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [projectId, setProjectId] = useState(initial?.project_id ?? "");
  const [versionId, setVersionId] = useState(initial?.version_id ?? "");
  const [command, setCommand] = useState(initial ? joinArgs(initial.command) : "");
  const [healthUrl, setHealthUrl] = useState(initial?.health_url ?? "");
  const [aliveTimeout, setAliveTimeout] = useState(String(initial?.alive_timeout_seconds ?? 30));
  const [hardTimeout, setHardTimeout] = useState(initial ? String(initial.hard_timeout_seconds ?? "") : "");
  const versions = useVersions(projectId || undefined);

  const save = useMutation({
    mutationFn: async () => {
      const body: Schemas["FunctionCreate"] = {
        name,
        description: description || null,
        project_id: projectId,
        version_id: versionId,
        command: splitArgs(command),
        health_url: healthUrl || null,
        alive_timeout_seconds: Number(aliveTimeout),
        hard_timeout_seconds: hardTimeout ? Number(hardTimeout) : null,
      };
      return initial
        ? unwrap(await api.PUT("/api/v1/functions/{function_id}", { params: { path: { function_id: initial.id } }, body }))
        : unwrap(await api.POST("/api/v1/functions", { body }));
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["functions"] });
      onDone();
    },
  });

  return (
    <form
      className="form"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <Field label="Name">
        <input value={name} onChange={(e) => setName(e.target.value)} required />
      </Field>
      <Field label="Description">
        <input value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      <Field label="Project">
        <select
          value={projectId}
          onChange={(e) => {
            setProjectId(e.target.value);
            setVersionId("");
          }}
          required
        >
          <option value="" disabled>
            Select a project
          </option>
          {projects.data?.map((project) => (
            <option key={project.id} value={project.id}>
              {project.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Version">
        <select value={versionId} onChange={(e) => setVersionId(e.target.value)} required disabled={!projectId}>
          <option value="" disabled>
            Select a version
          </option>
          {versions.data?.map((version) => (
            <option key={version.id} value={version.id}>
              v{version.version_number} ({version.status})
            </option>
          ))}
        </select>
      </Field>
      <Field label="Command">
        <input value={command} onChange={(e) => setCommand(e.target.value)} required />
      </Field>
      <Field label="Health URL">
        <input value={healthUrl} onChange={(e) => setHealthUrl(e.target.value)} />
      </Field>
      <Field label="Alive timeout (s)">
        <input type="number" min={1} value={aliveTimeout} onChange={(e) => setAliveTimeout(e.target.value)} required />
      </Field>
      <Field label="Hard timeout (s)">
        <input type="number" min={1} value={hardTimeout} onChange={(e) => setHardTimeout(e.target.value)} />
      </Field>
      <ErrorBox error={save.error} />
      <div className="row">
        <button className="primary" disabled={save.isPending}>
          {initial ? "Save" : "Create"}
        </button>
        <button type="button" onClick={onDone}>
          Cancel
        </button>
      </div>
    </form>
  );
}
