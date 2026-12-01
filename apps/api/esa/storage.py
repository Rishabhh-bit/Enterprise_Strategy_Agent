import contextlib
import socket
import struct
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from esa.config import get_settings


class VirusScanner(Protocol):
    def scan(self, bucket: str, key: str) -> None: ...


class NoOpVirusScanner:
    """Default virus-scan hook (no-op)."""

    def scan(self, bucket: str, key: str) -> None:
        return None


class ClamAVScanner:
    """ClamAV clamd INSTREAM scanner."""

    def __init__(self, host: str = "localhost", port: int = 3310) -> None:
        self.host = host
        self.port = port

    def scan(self, bucket: str, key: str) -> None:
        client = get_s3_client()
        obj = client.get_object(Bucket=bucket, Key=key)
        body = obj["Body"]
        with socket.create_connection((self.host, self.port), timeout=15) as sock:
            sock.sendall(b"zINSTREAM\0")
            while True:
                chunk = body.read(8192)
                if not chunk:
                    break
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            resp = sock.recv(4096).decode("utf-8", errors="replace").strip("\x00\r\n ")
        if "FOUND" in resp:
            raise ValueError(f"Malware detected by ClamAV: {resp}")
        if not resp.endswith("OK"):
            raise ValueError(f"Unexpected ClamAV response: {resp}")


def get_virus_scanner() -> VirusScanner:
    settings = get_settings()
    if settings.esa_clamav_enabled:
        return ClamAVScanner(host=settings.esa_clamav_host, port=settings.esa_clamav_port)
    return NoOpVirusScanner()


def get_s3_client() -> Any:
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def ensure_bucket() -> None:
    settings = get_settings()
    client = get_s3_client()
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except ClientError:
        client.create_bucket(Bucket=settings.s3_bucket)
    with contextlib.suppress(ClientError):
        client.put_bucket_cors(
            Bucket=settings.s3_bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedHeaders": ["*"],
                        "AllowedMethods": ["GET", "POST", "PUT", "HEAD"],
                        "AllowedOrigins": ["*"],
                        "ExposeHeaders": ["ETag"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )


def create_presigned_post(key: str, mime: str, max_bytes: int) -> dict[str, Any]:
    settings = get_settings()
    ensure_bucket()
    client = get_s3_client()
    post: dict[str, Any] = client.generate_presigned_post(
        Bucket=settings.s3_bucket,
        Key=key,
        Fields={"Content-Type": mime},
        Conditions=[
            {"Content-Type": mime},
            ["content-length-range", 1, max_bytes],
        ],
        ExpiresIn=900,
    )
    return post


def delete_object(key: str) -> None:
    settings = get_settings()
    client = get_s3_client()
    with contextlib.suppress(ClientError):
        client.delete_object(Bucket=settings.s3_bucket, Key=key)


def head_object(key: str) -> int:
    """Return object ContentLength in bytes or raise FileNotFoundError if missing."""
    settings = get_settings()
    client = get_s3_client()
    try:
        resp = client.head_object(Bucket=settings.s3_bucket, Key=key)
    except ClientError as exc:
        raise FileNotFoundError(f"Object not found in storage: {key}") from exc
    return int(resp["ContentLength"])


def read_object_prefix(key: str, num_bytes: int = 4096) -> bytes:
    """Read up to num_bytes from the start of an S3 object."""
    settings = get_settings()
    client = get_s3_client()
    try:
        resp = client.get_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Range=f"bytes=0-{num_bytes - 1}",
        )
    except ClientError as exc:
        raise FileNotFoundError(f"Object not found in storage: {key}") from exc
    data: bytes = resp["Body"].read(num_bytes)
    return data


_EXECUTABLE_PREFIXES = (
    b"MZ",  # PE/DOS executable (.exe, .dll)
    b"\x7fELF",  # ELF binary
    b"\xfe\xed\xfa\xce",  # Mach-O 32-bit
    b"\xfe\xed\xfa\xcf",  # Mach-O 64-bit
    b"\xcf\xfa\xed\xfe",  # Mach-O little-endian 64-bit
    b"\xca\xfe\xba\xbe",  # Mach-O universal / Java class
)


def _is_valid_utf8_prefix(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    # Allow up to 3 trailing bytes to be an incomplete UTF-8 sequence when sliced at 4096 bytes.
    for trim in range(min(4, len(data) + 1)):
        candidate = data[: len(data) - trim] if trim else data
        try:
            candidate.decode("utf-8", errors="strict")
            return True
        except UnicodeDecodeError:
            continue
    return False


def validate_magic_bytes(ext: str, header: bytes) -> None:
    """Verify uploaded file header matches its declared extension and is not an executable."""
    if not header:
        raise ValueError("Uploaded file is empty")
    for prefix in _EXECUTABLE_PREFIXES:
        if header.startswith(prefix):
            raise ValueError("Executable binaries are not permitted")

    ext_lower = ext.lower()
    if ext_lower == ".pdf":
        if not header.startswith(b"%PDF-"):
            raise ValueError("File content does not match .pdf signature (%PDF-)")
    elif ext_lower == ".parquet":
        if not header.startswith(b"PAR1"):
            raise ValueError("File content does not match .parquet signature (PAR1)")
    elif ext_lower in {".xlsx", ".docx", ".pptx"}:
        if not (header.startswith(b"PK\x03\x04") or header.startswith(b"PK\x05\x06")):
            raise ValueError(f"File content does not match {ext_lower} ZIP signature")
    elif ext_lower in {".csv", ".txt", ".json"}:
        if not _is_valid_utf8_prefix(header):
            raise ValueError(f"File content for {ext_lower} is not valid UTF-8 text")
        if ext_lower == ".json":
            stripped = header.lstrip()
            valid_json_start = (
                bool(stripped)
                and (
                    stripped[:1] in (b"{", b"[", b'"', b"t", b"f", b"n")
                    or stripped[:1].isdigit()
                )
            )
            if not valid_json_start:
                raise ValueError("File content does not look like valid JSON")
    else:
        raise ValueError(f"Unsupported file extension: {ext_lower}")
