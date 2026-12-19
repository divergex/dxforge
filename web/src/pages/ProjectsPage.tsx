import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { api, unwrap, type Schemas } from "../api/client";
import { useProjects } from "../api/hooks";
import { ProjectActions } from "../components/ProjectActions";
import { Empty, ErrorBox, Field, Loading } from "../components/ui";
import { formatTime } from "../lib/format";

export function ProjectsPage() {
  const projects = useProjects();
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [buildTool, setBuildTool] = useState<Schemas["ProjectCreate"]["build_tool"]>("none");

  const create = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/v1/projects", { body: { name, build_tool: buildTool } })),
    onSuccess: () => {
      setName("");
      return queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  return (
    <>
      <h2>Projects</h2>
      <Loading query={projects} />
      {projects.data?.length === 0 && <Empty>No projects yet.</Empty>}
      {projects.data && projects.data.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Build tool</th>
              <th>Created</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {projects.data.map((project) => (
              <tr key={project.id}>
                <td>
                  <Link to={`/projects/${project.id}`}>{project.name}</Link>
                </td>
                <td>{project.build_tool}</td>
                <td>{formatTime(project.created_at)}</td>
                <td className="actions">
                  <ProjectActions project={project} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>New project</h3>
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
        <Field label="Build tool">
          <select value={buildTool} onChange={(e) => setBuildTool(e.target.value as typeof buildTool)}>
            <option value="none">none</option>
            <option value="make">make</option>
            <option value="docker">docker</option>
          </select>
        </Field>
        <ErrorBox error={create.error} />
        <button className="primary" disabled={create.isPending}>
          Create
        </button>
      </form>
    </>
  );
}
