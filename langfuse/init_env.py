"""Writes .env with random secrets for the local Langfuse. Never overwrites an existing file."""

import secrets
import sys
from pathlib import Path

path = Path(__file__).parent / ".env"
if path.exists():
    sys.exit(f"{path} already exists")

names = ["POSTGRES_PASSWORD", "SALT", "CLICKHOUSE_PASSWORD", "MINIO_ROOT_PASSWORD", "REDIS_AUTH", "NEXTAUTH_SECRET"]
values = {n: secrets.token_hex(16) for n in names}
values["ENCRYPTION_KEY"] = secrets.token_hex(32)
values["LANGFUSE_PUBLIC_KEY"] = f"pk-lf-{secrets.token_hex(16)}"
values["LANGFUSE_SECRET_KEY"] = f"sk-lf-{secrets.token_hex(16)}"
values["LANGFUSE_USER_EMAIL"] = "dev@example.com"
values["LANGFUSE_USER_PASSWORD"] = secrets.token_urlsafe(16)
path.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
print(f"wrote {path}")
