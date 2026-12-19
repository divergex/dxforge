# <img src="docs/_static/forge.png" alt="dxforge icon, an anvil" width="64" height="64" /> dxforge

**dxforge** is the orchestration suite within the Divergex ecosystem,
designed to serve service meshes, secure communication, and containerized
infrastructure management for high-performance quantitative research and trading systems.

It is basically just a multi-tenant scheduling serverless platform,
but self-hosted on your own infrastructure.

## Main Usage

### Orchestration

The main purpose of dxforge is to use it to orchestrate and schedule processes.
Suppose you have a small prop trading setup, for yourself, a retailer, or family member,
or even a trading desk at a large firm.

We believe that everyone should own their own trading setup,
and dxforge is the tool to help you start with that.
At some point, you will want a more robust system instead of batching scripts
and building pipelines manually to organize your strategies
(or strategy! dxforge is aimed to both the small and large investors).

### **Service Discovery**

Moved to [dxcore](https://www.github.com/divergex/dxcore).

### **Containerization**

- Different users have different needs,
  and dxforge aims to allow you to run your services either
  in isolated containers or directly on your host machine.
  This should ensure that dependencies and configurations between strategies
  do not conflict according on your needs.
- Works with Docker and
  (in future also Kubernetes and Podman) to deploy, manage, and scale services.

## Features

These are our main objectives/requisites for all future features

- **Scalability**: Easily scale services up and down based or number of strategies.
- **Fault Tolerance**: Incorporate resiliency features like retries,
  fallbacks, and circuit breakers.
- **Interoperability**: Full integration with any languare (but still decoupled to)
  and other components of the divergex ecosystem, including `cadlag` and `dxcore`.

## Installation

### Prerequisites

The package `dxforge` is available in PyPI and can be installed via pip.
It requires **both**:

- Python 3.12+
- Docker with the `compose` plugin

### Self-hosting an instance

The necessary tools ship inside the package.

```bash
pip install dxforge
# setup 
forge create ~/<your-stack> # renders docker-compose.yml, bootstrap/, .env.example, secrets/
forge up --dir ~/dxforge-stack # starts Postgres, MinIO, OpenBao and the registry
forge bootstrap --dir ~/dxforge-stack # bootstraps credentials, service accounts and migrations

# running
forge run api --dir ~/dxforge-stack
```

`forge create` writes the published image tag matching the installed `dxforge`
version into `docker-compose.yml`.
To re-run it, use `--force` after upgrading.
Commands resolve the stack directory from `--dir`,
then `$FORGE_STACK_DIR`, then the working directory.

Root secrets are generated once into `<stack>/secrets`.
`forge down --volumes --dir <stack>` erases all stack data and credentials if you need.
The images above the dxforge one (Postgres, MinIO, OpenBao, registry) are pinned by digest.
You can resolve the digest with:

```bash
docker buildx imagetools inspect <image>:<tag> --format '{{.Manifest.Digest}}'
```

### Service mesh

The stack can also run the [dxcore](https://www.github.com/divergex/dxcore) service mesh,
backed by Redis so registrations survive restarts.
dxforge only references the mesh image, it does not depend on dxcore.

```bash
forge up --mesh --dir ~/dxforge-stack # also starts redis and the mesh on 127.0.0.1:8080
```

Configure it in the stack's `.env` (see `.env.example`):
`DXCORE_MESH_IMAGE`, `MESH_PORT` and `MESH_TTL_SECONDS`.
Services have to renew their registration within `MESH_TTL_SECONDS`, or the mesh drops them.
`forge down` stops the mesh too.

### Pushing a project

The same `forge` command works from a project directory, with git-like verbs.

```bash
forge init --name my-strategy --command "python main.py"  # writes forge.toml
forge command set run --kind service --health http://127.0.0.1:8765/health
forge remote add origin http://localhost:8000
forge login          # asks for your tenant API key
forge push           # packages the directory, uploads it, builds a new version
forge deploy         # creates or updates one function per command
forge log            # versions on the remote
```

`forge.toml` lists the project's name and build tool, its named commands (`argv`, `kind`, `health`,
`alive_timeout_seconds`, `hard_timeout_seconds`) and its remotes. Edit it by hand or with
`forge command add|set|rm|list` and `forge remote add|rm`. A rejected edit leaves the file untouched.
`forge push` packages the files git tracks (or the whole directory when it is not a repository),
minus anything listed in `.forgeignore`. API keys are kept in `~/.config/dxforge/credentials.toml`,
or taken from `FORGE_REMOTE_KEY`. Functions are named `<project>/<command>`.

### Settings

A project declares the values its code reads in `forge.toml`, one table per setting:

```toml
[settings.days]
type = "int"              # str, int, float, bool or list[str]
default = 756             # no default means the setting is required
description = "Trading days of history"

[settings.mode]
type = "str"
choices = ["daily", "weekly"]

[settings.api_key]
type = "str"
secret = true             # masked in logs; never has a default
```

`forge settings codegen` writes `settings.py` next to `forge.toml`. It needs only the standard library, so
it adds no dependency to the project:

```python
from settings import load

cfg = load()              # cfg.days is an int, cfg.api_key is a masked Secret (cfg.api_key.reveal())
```

`load()` takes each value from a flag (`--days 365`), else from the environment variable named after the setting in
capitals (`DAYS`), else from the default. Lists are comma separated, booleans take `true/false/yes/no/on/off/1/0`, and a
secret can also come from a file named by `<NAME>_FILE` (it has no flag, so it never shows in the process list). Every
problem is reported at once, and `--help` lists the settings. A setting whose capitals name a variable the system
already uses (`PATH`, `HOME`, `USER`, anything starting `PYTHON`, `LD_`, `LC_`, `FORGE_` or `CONDA`) is rejected.

The file records the declarations it was generated from. After editing the manifest, check it with
`python settings.py --check` (the path to `forge.toml` is relative to the file and defaults to the one next
to it or in its parent); it names every difference and exits 1 on any. Regenerate with `forge settings codegen`.

#### Settings on the platform

Each version's `forge.toml` settings are recorded when it is built. A function keeps its own values for them, and the
worker passes them as environment variables when a run starts, under the names `load()` reads (`DAYS`, `RECORDS_KEY`).
Secret values are kept in OpenBao (KV v2 at `secret/tenants/<tenant>/functions/<function>/<name>`): the API can write
and delete them but not read them back, and only the worker reads them. Runs do not inherit the platform's own
`FORGE_*` configuration.

```bash
curl "localhost:8000/api/v1/functions/$FN/settings" -H "Authorization: Bearer $KEY"   # what the version declares, and the stored values
curl "localhost:8000/api/v1/functions/$FN/settings?version_id=$V" -H "Authorization: Bearer $KEY"   # as another version declares them
curl -X PUT "localhost:8000/api/v1/functions/$FN/settings" -H "Authorization: Bearer $KEY" -H 'content-type: application/json' \
  -d '{"values": {"days": 365}, "secrets": {"api_key": "..."}}'
```

`values` replaces the stored values (an omitted setting falls back to its default), while `secrets` sets a secret by
name, removes it with `null`, and leaves the others alone. Both are checked against what the function's version declares.

`forge settings codegen` records the file in `forge.toml` (`[project] settings_file`), and `forge push` runs
`python settings.py --check` before it uploads anything, stopping with the differences if the file is stale.
With `forge settings codegen --check` the generated `load()` also verifies the file against the manifest each time
it runs (skipped when there is no `forge.toml` next to it or in its parent). Push executes that file, so it
trusts the project it is run in, like any build step.

### Docker services

A function built with `build_tool = "docker"` and scheduled with the `docker` executor runs as a container the
supervisor watches: it ends when the container exits, is stopped, or passes its hard timeout, and its output is logged
while it runs. A command in `forge.toml` can also declare

```toml
[commands.run]
argv = ["mongod"]
kind = "service"
ports = [27017]                  # container ports, each published on a free port of the host's 127.0.0.1
volumes = ["data:/data/db"]      # named volumes of the function, kept between runs

[commands.run.mesh]              # how the platform lists the service on the mesh (it cannot register itself)
name = "mongo"
scheme = "mongodb"
tags = ["mongodb", "database"]
```

`FORGE_MESH_URL` (the worker's setting) is where the platform registers it: `<scheme>://127.0.0.1:<published port of the
first port>`, tagged with yours and `tenant:<tenant id>` (tags of that form are refused from tenants), renewed while the
container runs and removed when it ends. Ports and volumes are refused on the `host` executor. The image's own
command runs; the container drops all capabilities, keeps a read-only root and runs as the image's user (`1000` when
the image names none).

### Event records

Strategies and brokers can keep a history of what they did in the API, one time-series collection per tenant. The
API stores it in the tenant's own MongoDB, which it finds on the mesh by the tags `mongodb` and `tenant:<tenant id>`:
run the `mongo` project from `dxforge-services/inbuilt` with the
`docker` executor. A tenant without one gets a 503 saying so. The tenant's API key authorises every call.

```bash
curl -X POST localhost:8000/api/v1/records/events -H "Authorization: Bearer $KEY" -H 'content-type: application/json' \
  -d '[{"role": "strategy", "source": "sma-cross", "kind": "order_sent", "strategy": "sma-cross", "ref": "paper/1", "data": {"side": "Buy"}}]'
curl "localhost:8000/api/v1/records/events?strategy=sma-cross&kind=order_sent" -H "Authorization: Bearer $KEY"
curl "localhost:8000/api/v1/records/strategies" -H "Authorization: Bearer $KEY"
```

An event has a `role` (`strategy` or `broker`), the `source` that wrote it, a `kind` such as `order_sent` or `fill`,
an optional `strategy`, an optional `ref` that ties a strategy's event to the broker's (`<broker>/<order id>`), a `ts`
(the server's time when left out) and a `data` object of at most 64 KiB. `GET /records/events` filters by `strategy`,
`source`, `role`, `kind`, `ref` (repeatable) and `since`, and returns the newest `limit` events oldest first.
The MongoDB being down or not found is a 503.

### Development

```bash
git clone https://github.com/divergex/dxforge.git
cd dxforge
# with virtualenv
# python -m venv .venv && source .venv/bin/activate
# with anaconda environment
# conda create -n dxforge python=3.12 && conda activate dxforge
pip install -e .
make setup # forge create .stack --force && forge bootstrap --dir .stack
```

If you need to reset the stack, `make reset` tears the stack down
and deletes its volumes and generated secrets.
The compose file is also part of the generation,
such that `forge create .stack --force` re-renders it after template changes.

## Usage

Once set up, you can configure your services to interact via **dxforge** for service discovery,
mesh registration, and secure communication. To enable these features:

1. **Service Registration**: Register services with the built-in discovery mechanism.
2. **Inter-Service Communication**: Utilize the provided protocols
   and channels for secure messaging.

Start the api itself with:

```
forge run api
```

### Running code and long-lived services

Code runs as a host process by default.
To run code, upload a zip and build a version.
Then, execution requires you to specify/create a executable function,
then submit a schedule (`POST /api/v1/schedules`),
and at least one worker (`forge worker start`) is then needed to run it.

- **Schedules**: `trigger_at` is set to the submit (or update) time,
  so the schedule fires as soon as there is a worker available.
  With a `rule` (`{"every": ...}` / `{"dates": ...}`) it repeats after that first run.
  To run again, simply `PUT` the schedule.
- **Timeouts** (per function):
  `hard_timeout_seconds` kills the process after that long.
  `health_url` (loopback only) is polled every few seconds,
  and if it does not answer 2xx for `alive_timeout_seconds` (counted from process start)
  the process is killed with status `unhealthy`.
- **Decoupled execution**: executions are ran as a detached supervised process.
- **Observe / stop**: `GET /executions/{id}`, `GET /executions/{id}/logs` (live while running),
  `POST /executions/{id}/stop`.
  Possible statuses: `running`, `success`, `failed`, `timeout`, `unhealthy`, `stopped`, `lost`.

## Contributing

If you'd like to contribute to the development of **dxforge**,
see the [CONTRIBUTING](CONTRIBUTING.md) guidelines for details on how to get started.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
