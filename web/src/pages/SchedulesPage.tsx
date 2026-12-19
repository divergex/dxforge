import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { api, unwrap, type Schemas } from "../api/client";
import { useFunctions, useSchedules, useVersions } from "../api/hooks";
import { RuleEditor } from "../components/RuleEditor";
import { Empty, ErrorBox, Field, Loading } from "../components/ui";
import { formatTime, shortId } from "../lib/format";
import { buildRule, describeRule, parseRule } from "../lib/rule";

type ScheduleOut = Schemas["ScheduleOut"];

function toBody(schedule: ScheduleOut, patch: Partial<Schemas["ScheduleCreate"]> = {}): Schemas["ScheduleCreate"] {
  return {
    function_id: schedule.function_id,
    version_id: schedule.version_id,
    rule: schedule.rule,
    enabled: schedule.enabled,
    executor_backend: schedule.executor_backend,
    ...patch,
  };
}

export function SchedulesPage() {
  const schedules = useSchedules();
  const functions = useFunctions();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<string | "new" | null>(null);

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["schedules"] });
  const update = useMutation({
    mutationFn: async ({ schedule, patch }: { schedule: ScheduleOut; patch?: Partial<Schemas["ScheduleCreate"]> }) =>
      unwrap(
        await api.PUT("/api/v1/schedules/{schedule_id}", {
          params: { path: { schedule_id: schedule.id } },
          body: toBody(schedule, patch),
        }),
      ),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.DELETE("/api/v1/schedules/{schedule_id}", { params: { path: { schedule_id: id } } })),
    onSuccess: refresh,
  });

  const functionName = (id: string) => functions.data?.find((fn) => fn.id === id)?.name ?? shortId(id);

  return (
    <>
      <div className="head">
        <h2>Schedules</h2>
        {editing === null && (
          <button className="primary" onClick={() => setEditing("new")}>
            New schedule
          </button>
        )}
      </div>
      <Loading query={schedules} />
      <ErrorBox error={update.error ?? remove.error} />
      {editing === "new" && <ScheduleForm onDone={() => setEditing(null)} />}
      {schedules.data?.length === 0 && editing === null && <Empty>No schedules yet.</Empty>}
      {schedules.data && schedules.data.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Function</th>
              <th>Repeat</th>
              <th>Backend</th>
              <th>Enabled</th>
              <th>Next trigger</th>
              <th>Last fired</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {schedules.data.map((schedule) =>
              editing === schedule.id ? (
                <tr key={schedule.id}>
                  <td colSpan={7}>
                    <ScheduleForm initial={schedule} onDone={() => setEditing(null)} />
                  </td>
                </tr>
              ) : (
                <tr key={schedule.id}>
                  <td>
                    <Link to={`/executions?schedule=${schedule.id}`}>{functionName(schedule.function_id)}</Link>
                  </td>
                  <td>{describeRule(schedule.rule)}</td>
                  <td>{schedule.executor_backend}</td>
                  <td>{schedule.enabled ? "yes" : "no"}</td>
                  <td>{formatTime(schedule.trigger_at)}</td>
                  <td>{formatTime(schedule.last_fired_at)}</td>
                  <td className="actions">
                    <button
                      disabled={update.isPending}
                      onClick={() => update.mutate({ schedule, patch: { enabled: true } })}
                    >
                      Run now
                    </button>
                    <button
                      disabled={update.isPending}
                      onClick={() => update.mutate({ schedule, patch: { enabled: !schedule.enabled } })}
                    >
                      {schedule.enabled ? "Disable" : "Enable"}
                    </button>
                    <button onClick={() => setEditing(schedule.id)}>Edit</button>
                    <button
                      className="danger"
                      disabled={remove.isPending}
                      onClick={() => confirm("Delete this schedule?") && remove.mutate(schedule.id)}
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

function ScheduleForm({ initial, onDone }: { initial?: ScheduleOut; onDone: () => void }) {
  const functions = useFunctions();
  const queryClient = useQueryClient();
  const [functionId, setFunctionId] = useState(initial?.function_id ?? "");
  const [versionId, setVersionId] = useState(initial?.version_id ?? "");
  const [backend, setBackend] = useState(initial?.executor_backend ?? "host");
  const [enabled, setEnabled] = useState(initial?.enabled ?? true);
  const [rule, setRule] = useState(parseRule(initial?.rule ?? null));
  const projectId = functions.data?.find((fn) => fn.id === functionId)?.project_id;
  const versions = useVersions(projectId);

  const save = useMutation({
    mutationFn: async () => {
      const body: Schemas["ScheduleCreate"] = {
        function_id: functionId,
        version_id: versionId || null,
        rule: buildRule(rule),
        enabled,
        executor_backend: backend,
      };
      return initial
        ? unwrap(await api.PUT("/api/v1/schedules/{schedule_id}", { params: { path: { schedule_id: initial.id } }, body }))
        : unwrap(await api.POST("/api/v1/schedules", { body }));
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["schedules"] });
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
      <Field label="Function">
        <select
          value={functionId}
          onChange={(e) => {
            setFunctionId(e.target.value);
            setVersionId("");
          }}
          required
        >
          <option value="" disabled>
            Select a function
          </option>
          {functions.data?.map((fn) => (
            <option key={fn.id} value={fn.id}>
              {fn.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Version override">
        <select value={versionId} onChange={(e) => setVersionId(e.target.value)} disabled={!functionId}>
          <option value="">function default</option>
          {versions.data?.map((version) => (
            <option key={version.id} value={version.id}>
              v{version.version_number} ({version.status})
            </option>
          ))}
        </select>
      </Field>
      <Field label="Executor backend">
        <select value={backend} onChange={(e) => setBackend(e.target.value)}>
          <option value="host">host process</option>
          <option value="docker">docker container</option>
        </select>
      </Field>
      <label className="check">
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        Enabled
      </label>
      <RuleEditor value={rule} onChange={setRule} />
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
