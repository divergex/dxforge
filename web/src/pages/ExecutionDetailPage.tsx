import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";

import { api, unwrap } from "../api/client";
import { POLL_MS, useFunctions } from "../api/hooks";
import { ErrorBox, Loading, Status } from "../components/ui";
import { formatDuration, formatTime } from "../lib/format";

export function ExecutionDetailPage() {
  const { executionId = "" } = useParams<{ executionId: string }>();
  const queryClient = useQueryClient();
  const functions = useFunctions();
  const [stream, setStream] = useState<"stdout" | "stderr">("stdout");

  const execution = useQuery({
    queryKey: ["execution", executionId],
    refetchInterval: (query) => (query.state.data?.status === "running" ? POLL_MS : false),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/executions/{execution_id}", { params: { path: { execution_id: executionId } } })),
  });
  const running = execution.data?.status === "running";

  const logs = useQuery({
    queryKey: ["execution-logs", executionId, running],
    refetchInterval: running ? POLL_MS : false,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/executions/{execution_id}/logs", { params: { path: { execution_id: executionId } } }),
      ),
  });

  const stop = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/executions/{execution_id}/stop", { params: { path: { execution_id: executionId } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["execution", executionId] }),
  });

  const text = logs.data?.[stream] ?? "";
  const pre = useRef<HTMLPreElement>(null);
  const stuck = useRef(true);
  useEffect(() => {
    const el = pre.current;
    if (el && stuck.current) el.scrollTop = el.scrollHeight;
  }, [text]);

  const data = execution.data;
  const fn = functions.data?.find((item) => item.id === data?.function_id);

  return (
    <>
      <p>
        <Link to="/executions">Executions</Link> / {executionId.slice(0, 8)}
      </p>
      <Loading query={execution} />
      {data && (
        <>
          <div className="head">
            <h2>
              {fn?.name ?? "Execution"} <Status value={data.status} />
            </h2>
            {running && (
              <button className="danger" disabled={stop.isPending || data.stop_requested} onClick={() => stop.mutate()}>
                {data.stop_requested ? "Stopping..." : "Stop"}
              </button>
            )}
          </div>
          <ErrorBox error={stop.error} />
          <dl className="props">
            <dt>Backend</dt>
            <dd>{data.executor_backend}</dd>
            <dt>Started</dt>
            <dd>{formatTime(data.started_at)}</dd>
            <dt>Finished</dt>
            <dd>{formatTime(data.finished_at)}</dd>
            <dt>Duration</dt>
            <dd>{formatDuration(data.duration_seconds)}</dd>
            <dt>Exit code</dt>
            <dd>{data.exit_code ?? "-"}</dd>
            <dt>Heartbeat</dt>
            <dd>{formatTime(data.heartbeat_at)}</dd>
          </dl>

          <div className="tabs">
            <button className={stream === "stdout" ? "active" : ""} onClick={() => setStream("stdout")}>
              stdout
            </button>
            <button className={stream === "stderr" ? "active" : ""} onClick={() => setStream("stderr")}>
              stderr
            </button>
          </div>
          <ErrorBox error={logs.error} />
          <pre
            ref={pre}
            className="logs"
            onScroll={(e) => {
              const el = e.currentTarget;
              stuck.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
            }}
          >
            {text || (logs.isPending ? "Loading..." : "(empty)")}
          </pre>
        </>
      )}
    </>
  );
}
