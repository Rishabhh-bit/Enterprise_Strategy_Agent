from typing import Any


class FakeDriveClient:
    """In-memory test double for Google Drive connector unit tests."""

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
