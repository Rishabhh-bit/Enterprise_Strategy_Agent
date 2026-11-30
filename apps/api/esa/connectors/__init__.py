from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ConnectorItem:
    external_id: str
    name: str
    mime: str
    size_bytes: int
    acl_groups: list[str] = field(default_factory=lambda: ["all"])


class Connector(Protocol):
    kind: str

    def list_items(self, prefix: str = "") -> list[ConnectorItem]: ...
    def fetch_bytes(self, external_id: str) -> bytes: ...
