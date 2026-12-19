import { useQuery } from "@tanstack/react-query";
import { Fragment, useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import { POLL_MS } from "../api/hooks";
import { discover } from "../api/mesh";
import { Empty, Loading } from "../components/ui";
import { shortId } from "../lib/format";

export function MeshPage() {
  const [params, setParams] = useSearchParams();
  const selected = params.getAll("tag");
  const search = params.get("q") ?? "";
  const [open, setOpen] = useState<Set<string>>(new Set());

  const services = useQuery({ queryKey: ["mesh"], queryFn: discover, refetchInterval: POLL_MS });

  const tagCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const service of services.data ?? []) {
      for (const tag of service.tags) counts.set(tag, (counts.get(tag) ?? 0) + 1);
    }
    return [...counts.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [services.data]);

  const rows = (services.data ?? []).filter(
    (service) =>
      selected.every((tag) => service.tags.includes(tag)) &&
      `${service.name} ${service.url}`.toLowerCase().includes(search.toLowerCase()),
  );

  const update = (change: (next: URLSearchParams) => void) => {
    const next = new URLSearchParams(params);
    change(next);
    setParams(next, { replace: true });
  };
  const toggleTag = (tag: string) =>
    update((next) => {
      const tags = next.getAll("tag");
      next.delete("tag");
      for (const kept of tags.includes(tag) ? tags.filter((t) => t !== tag) : [...tags, tag]) {
        next.append("tag", kept);
      }
    });
  const toggleOpen = (uuid: string) =>
    setOpen((current) => {
      const next = new Set(current);
      if (!next.delete(uuid)) next.add(uuid);
      return next;
    });

  return (
    <>
      <h2>Mesh</h2>
      <Loading query={services} />
      {services.data && (
        <>
          <div className="row filters">
            <input
              type="search"
              placeholder="Search"
              value={search}
              onChange={(e) =>
                update((next) => {
                  if (e.target.value) next.set("q", e.target.value);
                  else next.delete("q");
                })
              }
            />
            <span className="chips">
              {tagCounts.map(([tag, count]) => (
                <button
                  key={tag}
                  className={`chip${selected.includes(tag) ? " active" : ""}`}
                  onClick={() => toggleTag(tag)}
                >
                  {tag} <small>{count}</small>
                </button>
              ))}
            </span>
            {(selected.length > 0 || search) && (
              <button onClick={() => update((next) => {
                next.delete("tag");
                next.delete("q");
              })}>
                Clear
              </button>
            )}
          </div>
          {rows.length === 0 && <Empty>{services.data.length === 0 ? "No services registered." : "No services match."}</Empty>}
          {rows.length > 0 && (
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>URL</th>
                  <th>Protocols</th>
                  <th>Tags</th>
                  <th>Endpoints</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((service) => {
                  const endpoints = Object.entries(service.endpoints).sort(([a], [b]) => a.localeCompare(b));
                  const expanded = open.has(service.uuid);
                  return (
                    <Fragment key={service.uuid}>
                      <tr>
                        <td>
                          <button className="link" onClick={() => toggleOpen(service.uuid)}>
                            {expanded ? "▾" : "▸"} {service.name}
                          </button>
                          <small className="block">{shortId(service.uuid)}</small>
                        </td>
                        <td>
                          <code>{service.url}</code>
                        </td>
                        <td>{service.protocols.join(", ")}</td>
                        <td>
                          <span className="chips">
                            {service.tags.map((tag) => (
                              <button
                                key={tag}
                                className={`chip${selected.includes(tag) ? " active" : ""}`}
                                onClick={() => toggleTag(tag)}
                              >
                                {tag}
                              </button>
                            ))}
                          </span>
                        </td>
                        <td>{endpoints.length}</td>
                      </tr>
                      {expanded && (
                        <tr>
                          <td colSpan={5}>
                            {endpoints.length === 0 ? (
                              <Empty>No endpoints.</Empty>
                            ) : (
                              <table className="nested">
                                <thead>
                                  <tr>
                                    <th>Endpoint</th>
                                    <th>Protocols</th>
                                    <th>Description</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {endpoints.map(([name, endpoint]) => (
                                    <tr key={name}>
                                      <td>
                                        <code>{`${service.url.replace(/\/$/, "")}/${name}`}</code>
                                      </td>
                                      <td>{endpoint.protocols.join(", ")}</td>
                                      <td>{endpoint.description ?? ""}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          )}
        </>
      )}
    </>
  );
}
