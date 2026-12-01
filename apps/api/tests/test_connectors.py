import uuid

from esa.config import get_settings
from esa.connectors.gdrive import GoogleDriveConnector
from esa.connectors.s3 import S3Connector
from esa.storage import ensure_bucket, get_s3_client
from tests.support.fake_drive import FakeDriveClient


def test_s3_connector_with_permission_mapping() -> None:
    settings = get_settings()
    ensure_bucket()
    s3 = get_s3_client()
    prefix = f"conn-test-{uuid.uuid4()}/"
    fin_key = f"{prefix}finance/q3_budget.csv"
    pub_key = f"{prefix}public/readme.txt"

    s3.put_object(Bucket=settings.s3_bucket, Key=fin_key, Body=b"col\n1\n")
    s3.put_object(Bucket=settings.s3_bucket, Key=pub_key, Body=b"hello")

    try:
        conn = S3Connector(
            client=s3,
            bucket=settings.s3_bucket,
            prefix_acl_map={f"{prefix}finance/": ["finance"]},
        )
        items = {i.external_id: i for i in conn.list_items(prefix=prefix)}
        assert items[fin_key].acl_groups == ["finance"]
        assert items[pub_key].acl_groups == ["all"]
        assert conn.fetch_bytes(pub_key) == b"hello"
    finally:
        s3.delete_object(Bucket=settings.s3_bucket, Key=fin_key)
        s3.delete_object(Bucket=settings.s3_bucket, Key=pub_key)


def test_gdrive_connector_mock_and_permissions() -> None:
    mock_client = FakeDriveClient(
        files={
            "f1": (
                {
                    "id": "f1",
                    "name": "Board_Deck.pdf",
                    "mimeType": "application/pdf",
                    "size": 12,
                    "parents": ["folder_exec"],
                    "permissions": [{"type": "group", "emailAddress": "exec@acme.com"}],
                },
                b"%PDF-1.4 ...",
            )
        }
    )
    conn = GoogleDriveConnector(client=mock_client)
    items = conn.list_items(prefix="folder_exec")
    assert len(items) == 1
    assert items[0].name == "Board_Deck.pdf"
    assert items[0].acl_groups == ["exec@acme.com"]
    assert conn.fetch_bytes("f1") == b"%PDF-1.4 ..."
