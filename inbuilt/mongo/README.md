# mongo

A MongoDB for your tenant, run as a project you own: it is pushed, deployed and scheduled like any other, in the
`docker` executor.

```bash
forge push --deploy                    # builds the image and creates the function mongo/run
# schedule it with executor_backend "docker"
```

- `ports = [27017]` publishes the server on a free port of the host's `127.0.0.1`.
- `volumes = ["data:/data/db"]` is a named volume of the function, so the data outlives a run.
- `[commands.run.mesh]` lists it on the mesh as `mongo`, with the tags `mongodb`, `database` and `tenant:<your tenant id>`;
  find it with `MeshClient(url).discover(["mongodb", "tenant:<id>"])`. The records API connects to it the same way.

The server runs without authentication and is reachable by every process on the host, so it holds nothing secret until
runs are isolated from each other. To change the version, edit the image in `Dockerfile`.
