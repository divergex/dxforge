import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";

import { api, unwrap } from "../api/client";
import { POLL_MS, useFunctions } from "../api/hooks";
import { Empty, Loading, Status } from "../components/ui";
import { formatDuration, formatTime, shortId } from "../lib/format";

const STATUSES = ["running", "success", "failed", "timeout", "unhealthy", "stopped", "lost"];

export function ExecutionsPage() {
  const [params, setParams] = useSearchParams();
  const functionId = params.get("function") ?? "";
  const scheduleId = params.get("schedule") ?? "";
  const status = params.get("status") ?? "";
  const functions = useFunctions();

  const executions = useQuery({
    queryKey: ["executions", functionId, scheduleId],
    refetchInterval: POLL_MS,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/executions", {
          params: { query: { function_id: functionId || null, schedule_id: scheduleId || null } },
        }),
      ),
  });

  const setFilter = (name: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    setParams(next, { replace: true });
  };

  const functionName = (id: string) => functions.data?.find((fn) => fn.id === id)?.name ?? shortId(id);
  const rows = executions.data?.filter((execution) => !status || execution.status === status);

  return (
    <>
      <h2>Executions</h2>
      <div className="row filters">
        <select value={functionId} onChange={(e) => setFilter("function", e.target.value)}>
          <option value="">All functions</option>
          {functions.data?.map((fn) => (
            <option key={fn.id} value={fn.id}>
              {fn.name}
            </option>
          ))}
        </select>
        <select value={status} onChange={(e) => setFilter("status", e.target.value)}>
          <option value="">All statuses</option>
          {STATUSES.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        {scheduleId && (
          <button onClick={() => setFilter("schedule", "")}>Schedule {shortId(scheduleId)} ✕</button>
        )}
      </div>
      <Loading query={executions} />
      {rows?.length === 0 && <Empty>No executions match.</Empty>}
      {rows && rows.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Function</th>
              <th>Status</th>
              <th>Backend</th>
              <th>Started</th>
              <th>Duration</th>
              <th>Exit</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((execution) => (
              <tr key={execution.id}>
                <td>
                  <Link to={`/executions/${execution.id}`}>{functionName(execution.function_id)}</Link>
                </td>
                <td>
                  <Status value={execution.status} />
                </td>
                <td>{execution.executor_backend}</td>
                <td>{formatTime(execution.started_at)}</td>
                <td>{formatDuration(execution.duration_seconds)}</td>
                <td>{execution.exit_code ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
