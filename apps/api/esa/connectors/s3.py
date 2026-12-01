import mimetypes
from typing import Any

from esa.connectors import ConnectorItem


class S3Connector:
    kind = "s3"

    def __init__(
        self,
        client: Any,
        bucket: str,
        prefix_acl_map: dict[str, list[str]] | None = None,
    ) -> None:
        self._client = client
        self._bucket = bucket
        self._prefix_acl_map = prefix_acl_map or {}

    def _map_acl(self, key: str) -> list[str]:
        for prefix, groups in self._prefix_acl_map.items():
            if key.startswith(prefix):
                return list(groups)
        return ["all"]

    def list_items(self, prefix: str = "") -> list[ConnectorItem]:
        resp = self._client.list_objects_v2(Bucket=self._bucket, Prefix=prefix)
        items: list[ConnectorItem] = []
        for obj in resp.get("Contents", []):
            key = str(obj["Key"])
            if key.endswith("/"):
                continue
            mime, _ = mimetypes.guess_type(key)
            items.append(
                ConnectorItem(
                    external_id=key,
                    name=key.rsplit("/", 1)[-1],
                    mime=mime or "application/octet-stream",
                    size_bytes=int(obj.get("Size", 0)),
                    acl_groups=self._map_acl(key),
                )
            )
        return items

    def fetch_bytes(self, external_id: str) -> bytes:
        obj = self._client.get_object(Bucket=self._bucket, Key=external_id)
        data: bytes = obj["Body"].read()
        return data
