import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRETS_DIR = Path(os.environ.get("FORGE_STACK_DIR", ROOT / ".stack")) / "secrets"


def _read(name: str) -> str | None:
    path = SECRETS_DIR / name
    return path.read_text().strip() if path.exists() else None


def _seed_environment() -> None:
    if os.environ.get("FORGE_BAO_INGEST_TOKEN"):
        return
    db_user = _read("postgres_app_user.txt") or "forge_app"
    db_password = _read("postgres_app_password.txt")
    if db_password:
        _ = os.environ.setdefault(
            "FORGE_DATABASE_URL",
            f"postgresql+psycopg://{db_user}:{db_password}@127.0.0.1:5432/forge",
        )
    for var, file in (
        ("FORGE_BAO_INGEST_TOKEN", "openbao_app_server_token.txt"),
        ("FORGE_BAO_EXEC_TOKEN", "openbao_worker_token.txt"),
        ("FORGE_MINIO_INGEST_SECRET_KEY", "minio_app_server_secret.txt"),
        ("FORGE_MINIO_EXEC_SECRET_KEY", "minio_worker_secret.txt"),
        ("FORGE_API_KEY_PEPPER", "api_key_pepper.txt"),
        ("FORGE_REGISTRY_PASSWORD", "registry_password.txt"),
    ):
        value = _read(file)
        if value:
            _ = os.environ.setdefault(var, value)


_seed_environment()


MONGO_IMAGE = "mongo:7.0@sha256:542095b9517562dbbd4dd061a19459168237eb5f26841ac0e56c89ebb2eb4173"


def _start_mongo():
    import socket
    import time

    import docker

    try:
        client = docker.from_env()
        client.ping()
    except Exception:
        return None
    container = client.containers.run(MONGO_IMAGE, detach=True, ports={"27017/tcp": ("127.0.0.1", None)})
    container.reload()
    port = int(container.attrs["NetworkSettings"]["Ports"]["27017/tcp"][0]["HostPort"])
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return container, f"mongodb://127.0.0.1:{port}"
        except OSError:
            time.sleep(0.3)
    container.remove(force=True)
    return None


import pytest  # noqa: E402


@pytest.fixture(scope="session")
def mongo_uri():
    started = _start_mongo()
    if started is None:
        pytest.skip("docker is not reachable")
    container, uri = started
    yield uri
    container.remove(force=True)


@pytest.fixture(scope="session")
def other_mongo_uri():
    started = _start_mongo()
    if started is None:
        pytest.skip("docker is not reachable")
    container, uri = started
    yield uri
    container.remove(force=True)


_created_tenants: list = []


def _remember_tenant(_mapper, _connection, tenant) -> None:
    _created_tenants.append(tenant.id)


@pytest.fixture(scope="session", autouse=True)
def _remove_tenants_the_tests_created():
    from sqlalchemy import event

    from dxforge.db.models import Tenant

    event.listen(Tenant, "after_insert", _remember_tenant)
    yield
    event.remove(Tenant, "after_insert", _remember_tenant)
    if _created_tenants:
        _remove_tenants(list(_created_tenants))


def _remove_tenants(tenant_ids) -> None:
    import warnings

    import docker
    from sqlalchemy import delete, select

    from dxforge.crypto.secret_store import secret_writer
    from dxforge.db.models import Function, Tenant, Version
    from dxforge.db.session import engine, session_factory
    from dxforge.storage.object_store import build_ingest_store

    try:
        store, secrets, volumes = build_ingest_store(), secret_writer(), docker.from_env().volumes
    except Exception as error:
        warnings.warn(f"tests could not clean up their tenants: {error}")
        return
    for tenant_id in tenant_ids:
        session = session_factory(tenant_id)
        try:
            keys = list(session.execute(select(Version.code_object_key)).scalars())
            functions = [(f.id, list(f.secret_names)) for f in session.execute(select(Function)).scalars()]
        finally:
            session.close()
        for function_id, names in functions:
            for name in names:
                try:
                    secrets.delete(tenant_id, function_id, name)
                except Exception as error:
                    warnings.warn(f"secret {name} of {function_id}: {error}")
            try:
                for volume in volumes.list(filters={"name": f"dxforge-{function_id}"}):
                    volume.remove(force=True)
            except Exception as error:
                warnings.warn(f"volumes of {function_id}: {error}")
        for key in keys:
            try:
                store.delete_object(key)
            except Exception as error:
                warnings.warn(f"object {key}: {error}")
    with engine.begin() as connection:
        _ = connection.execute(delete(Tenant).where(Tenant.id.in_(tenant_ids)))
