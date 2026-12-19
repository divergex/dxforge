import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { api, unwrap, uploadArchive, type Schemas } from "../api/client";
import { useProjects, useVersions } from "../api/hooks";
import { ProjectActions } from "../components/ProjectActions";
import { Empty, ErrorBox, Field, Loading, Status } from "../components/ui";
import { formatTime } from "../lib/format";

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const projects = useProjects();
  const versions = useVersions(projectId, true);
  const project = projects.data?.find((item) => item.id === projectId);

  return (
    <>
      <p>
        <Link to="/projects">Projects</Link> / {project?.name ?? projectId}
      </p>
      <div className="head">
        <h2>{project?.name ?? "Project"}</h2>
        {project && <ProjectActions project={project} onDeleted={() => navigate("/projects")} />}
      </div>

      <h3>Versions</h3>
      <Loading query={versions} />
      {versions.data?.length === 0 && <Empty>No versions built yet.</Empty>}
      {versions.data && versions.data.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Status</th>
              <th>Runtime</th>
              <th>Build tool</th>
              <th>Created</th>
            </tr>
          </thead>
          <tbody>
            {versions.data.map((version) => (
              <tr key={version.id}>
                <td>{version.version_number}</td>
                <td>
                  <Status value={version.status} />
                </td>
                <td>{version.runtime}</td>
                <td>{version.build_tool}</td>
                <td>{formatTime(version.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {project && <BuildForm projectId={project.id} />}
    </>
  );
}

function BuildForm({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [source, setSource] = useState<"zip" | "git">("zip");
  const [file, setFile] = useState<File | null>(null);
  const [repoUrl, setRepoUrl] = useState("");
  const [credentialId, setCredentialId] = useState("");
  const [runtime, setRuntime] = useState("");
  const [buildTool, setBuildTool] = useState("");
  const [buildCommand, setBuildCommand] = useState("");

  const build = useMutation({
    mutationFn: async () => {
      const body: Schemas["BuildRequest"] = {
        runtime: runtime || null,
        build_tool: (buildTool || null) as Schemas["BuildRequest"]["build_tool"],
        build_command: buildCommand || null,
      };
      if (source === "zip") {
        if (!file) throw new Error("choose a zip archive");
        body.file_id = await uploadArchive(file);
      } else {
        body.repo_url = repoUrl;
        body.credential_id = credentialId || null;
      }
      return unwrap(
        await api.POST("/api/v1/projects/{project_id}/build", { params: { path: { project_id: projectId } }, body }),
      );
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["versions", projectId] }),
  });

  return (
    <>
      <h3>Build a new version</h3>
      <form
        className="form"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          build.mutate();
        }}
      >
        <div className="tabs">
          <button type="button" className={source === "zip" ? "active" : ""} onClick={() => setSource("zip")}>
            Zip upload
          </button>
          <button type="button" className={source === "git" ? "active" : ""} onClick={() => setSource("git")}>
            Git repository
          </button>
        </div>
        {source === "zip" ? (
          <Field label="Archive">
            <input type="file" accept=".zip,application/zip" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
        ) : (
          <>
            <Field label="Repository URL">
              <input value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} required />
            </Field>
            <Field label="Credential ID">
              <input value={credentialId} onChange={(e) => setCredentialId(e.target.value)} />
            </Field>
          </>
        )}
        <Field label="Runtime">
          <input value={runtime} onChange={(e) => setRuntime(e.target.value)} />
        </Field>
        <Field label="Build tool">
          <select value={buildTool} onChange={(e) => setBuildTool(e.target.value)}>
            <option value="">project default</option>
            <option value="none">none</option>
            <option value="make">make</option>
            <option value="docker">docker</option>
          </select>
        </Field>
        <Field label="Build command">
          <input value={buildCommand} onChange={(e) => setBuildCommand(e.target.value)} />
        </Field>
        <ErrorBox error={build.error} />
        <button className="primary" disabled={build.isPending}>
          {build.isPending ? "Building..." : "Build"}
        </button>
      </form>
    </>
  );
}
