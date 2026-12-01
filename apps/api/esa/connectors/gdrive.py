from typing import Any, Protocol

from esa.connectors import ConnectorItem


class DriveClientProtocol(Protocol):
    def list_files(self, folder_id: str) -> list[dict[str, Any]]: ...
    def download_file(self, file_id: str) -> bytes: ...


class MockDriveClient:
    """In-memory mock for environments without Google Drive OAuth credentials."""

    def __init__(self, files: dict[str, tuple[dict[str, Any], bytes]] | None = None) -> None:
        self._files = files or {}

    def list_files(self, folder_id: str) -> list[dict[str, Any]]:
        return [
            meta
            for meta, _ in self._files.values()
            if not folder_id or folder_id in meta.get("parents", [])
        ]

    def download_file(self, file_id: str) -> bytes:
        if file_id not in self._files:
            raise FileNotFoundError(f"Drive file not found: {file_id}")
        return self._files[file_id][1]


def map_drive_permissions(permissions: list[dict[str, Any]]) -> list[str]:
    groups: list[str] = []
    for perm in permissions:
        ptype = perm.get("type")
        if ptype == "anyone" or ptype == "domain":
            groups.append("all")
        elif ptype == "group" and perm.get("emailAddress"):
            groups.append(str(perm["emailAddress"]).lower())
        elif ptype == "user" and perm.get("emailAddress"):
            groups.append(f"user:{str(perm['emailAddress']).lower()}")
    return sorted(set(groups)) or ["all"]


class GoogleDriveConnector:
    kind = "gdrive"

    def __init__(self, client: DriveClientProtocol | None = None) -> None:
        self._client = client or MockDriveClient()

    def list_items(self, prefix: str = "") -> list[ConnectorItem]:
        items: list[ConnectorItem] = []
        for f in self._client.list_files(prefix):
            items.append(
                ConnectorItem(
                    external_id=str(f["id"]),
                    name=str(f["name"]),
                    mime=str(f.get("mimeType", "application/octet-stream")),
                    size_bytes=int(f.get("size", 0)),
                    acl_groups=map_drive_permissions(list(f.get("permissions", []))),
                )
            )
        return items

    def fetch_bytes(self, external_id: str) -> bytes:
        return self._client.download_file(external_id)
