import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, unwrap, type Schemas } from "../api/client";
import { ErrorBox } from "./ui";

export function ProjectActions({
  project,
  onDeleted,
}: {
  project: Schemas["ProjectOut"];
  onDeleted?: () => void;
}) {
  const queryClient = useQueryClient();
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(project.name);

  const rename = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PUT("/api/v1/projects/{project_id}", {
          params: { path: { project_id: project.id } },
          body: { name },
        }),
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      setRenaming(false);
    },
  });

  const remove = useMutation({
    mutationFn: async () =>
      unwrap(await api.DELETE("/api/v1/projects/{project_id}", { params: { path: { project_id: project.id } } })),
    onSuccess: () => {
      onDeleted?.();
      queryClient.removeQueries({ queryKey: ["versions", project.id] });
      for (const key of ["projects", "functions", "schedules", "executions"]) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
  });

  if (renaming) {
    return (
      <div className="row">
        <input value={name} onChange={(e) => setName(e.target.value)} autoFocus />
        <button className="primary" disabled={rename.isPending || !name.trim()} onClick={() => rename.mutate()}>
          Save
        </button>
        <button
          onClick={() => {
            setRenaming(false);
            setName(project.name);
            rename.reset();
          }}
        >
          Cancel
        </button>
        <ErrorBox error={rename.error} />
      </div>
    );
  }

  return (
    <div>
      <button onClick={() => setRenaming(true)}>Rename</button>{" "}
      <button
        className="danger"
        disabled={remove.isPending}
        onClick={() =>
          confirm(`Delete "${project.name}" with all its versions, functions, schedules and executions?`) &&
          remove.mutate()
        }
      >
        Delete
      </button>
      <ErrorBox error={remove.error} />
    </div>
  );
}
