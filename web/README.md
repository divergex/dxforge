# dxforge-ui

Web console for [dxforge](https://github.com/divergex/dxforge): projects and builds, functions,
schedules, executions and live logs, plus a view of the services on the
[dxcore](https://github.com/divergex/dxcore) mesh. It is a static single-page app that talks to the
dxforge HTTP API with a tenant API key. It has no backend of its own.

Anything about *what* is being run (strategy editing, P&L, dashboards) is out of scope.

## Run

The API must be reachable from the container, so bind it to all interfaces:

```bash
forge run api --host 0.0.0.0 --dir ~/dxforge-stack
```

```bash
docker run --rm -p 8090:8080 \
  --add-host=host.docker.internal:host-gateway \
  -e DXFORGE_API_URL=http://host.docker.internal:8000 \
  -e MESH_URL=http://host.docker.internal:8080 \
  ghcr.io/divergex/dxforge-ui
```

Then open <http://localhost:8090>. Or `docker compose up --build` from this repository.

| Variable          | Default                           | Purpose                                                       |
| ----------------- | --------------------------------- | ------------------------------------------------------------- |
| `DXFORGE_API_URL` | `http://host.docker.internal:8000` | dxforge API the container proxies `/api/` to                  |
| `MESH_URL`        | `http://host.docker.internal:8080` | dxcore mesh the container proxies `/mesh-api/` to             |
| `UI_MAX_UPLOAD`   | `100m`                            | Max zip upload; keep at or above dxforge's `max_upload_bytes` |

The container serves the app and proxies `/api/` and `/mesh-api/` on the same origin, so neither
dxforge nor the mesh needs CORS configuration.

## Sign in

Paste a tenant API key, or create a tenant from the login screen (the key is shown once). The key
is held in `sessionStorage` and dropped when the tab closes.

## Mesh

The Mesh tab lists the services registered on the mesh with their URL, protocols, tags and endpoints
(expand a row for the endpoint URLs and descriptions). Click a tag to filter; several tags narrow the
list to services that have all of them. The search box matches name and URL, and the filters are kept
in the page URL. The list refreshes every few seconds.

Tags are set by the service when it registers (`"tags": [...]` in `POST /services`), so they need a
dxcore mesh that supports them.

## Development

```bash
npm install
npm run dev     # http://localhost:5173, proxies /api to $DXFORGE_API_URL (default http://127.0.0.1:8000)
                # and /mesh-api to $MESH_URL (default http://127.0.0.1:8080)
npm run build   # typecheck + production bundle
```

API types are generated from `openapi.json`. After the dxforge API changes:

```bash
npm run gen:openapi   # needs dxforge installed in the active Python environment
npm run gen:api
```

## Known gaps in the dxforge API

The UI works around these; fixing them in dxforge would improve it.

- No `GET /tenants/me`: rotating a key needs the tenant ID, which is only known at registration.
- No `GET /credentials`: credential IDs must be copied when created.
- `GET /executions` has no pagination or `status` filter (status is filtered client-side), and logs
  have no offset, so each poll refetches the full log.
- No workers endpoint, so the UI cannot tell why a schedule is not firing.
