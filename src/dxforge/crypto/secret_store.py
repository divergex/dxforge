import uuid
from typing import cast, final

import hvac

from dxforge.config import settings


@final
class SecretStore:

    def __init__(self, url: str, token: str, mount: str) -> None:
        self._client = hvac.Client(url=url, token=token)
        self._mount = mount

    @staticmethod
    def _path(tenant_id: uuid.UUID, function_id: uuid.UUID, name: str) -> str:
        return f"tenants/{tenant_id}/functions/{function_id}/{name}"

    def put(self, tenant_id: uuid.UUID, function_id: uuid.UUID, name: str, value: str) -> None:
        _ = self._client.secrets.kv.v2.create_or_update_secret(
            path=self._path(tenant_id, function_id, name),
            secret={"value": value},
            mount_point=self._mount,
        )

    def delete(self, tenant_id: uuid.UUID, function_id: uuid.UUID, name: str) -> None:
        _ = self._client.secrets.kv.v2.delete_metadata_and_all_versions(
            path=self._path(tenant_id, function_id, name), mount_point=self._mount
        )

    def get(self, tenant_id: uuid.UUID, function_id: uuid.UUID, name: str) -> str:
        response = cast(
            dict[str, dict[str, dict[str, str]]],
            self._client.secrets.kv.v2.read_secret_version(
                path=self._path(tenant_id, function_id, name),
                mount_point=self._mount,
                raise_on_deleted_version=True,
            ),
        )
        return response["data"]["data"]["value"]


def secret_writer() -> SecretStore:
    return SecretStore(settings.bao_addr, settings.bao_ingest_token, settings.bao_kv_mount)


def secret_reader() -> SecretStore:
    return SecretStore(settings.bao_addr, settings.bao_exec_token, settings.bao_kv_mount)
