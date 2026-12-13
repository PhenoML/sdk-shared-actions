"""Import a dispatch payload, keeping the committed spec intact on decode errors."""

import base64
import gzip
import hashlib
import json
import os
import zlib
from pathlib import Path

from policy import SPEC_PATH

if os.environ.get("GITHUB_EVENT_NAME") != "repository_dispatch":
    raise SystemExit(0)

# Read the event file directly so the encoded spec stays out of step logs.
event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
payload = event.get("client_payload")
if not isinstance(payload, dict):
    raise SystemExit("repository_dispatch must include an OpenAPI client_payload")
encoding = payload.get("spec_encoding") or "base64"
if encoding not in ("base64", "gzip+base64"):
    raise SystemExit("spec_encoding must be base64 or gzip+base64")
try:
    spec = base64.b64decode(payload.get("spec_b64", ""), validate=True)
except (TypeError, ValueError):
    raise SystemExit("spec_b64 must be a valid base64 OpenAPI document") from None
if encoding == "gzip+base64":
    try:
        spec = gzip.decompress(spec)
    except (gzip.BadGzipFile, EOFError, zlib.error):
        raise SystemExit(
            "spec_b64 must contain a valid gzip OpenAPI document"
        ) from None
if not spec:
    raise SystemExit("spec_b64 must contain the upstream OpenAPI document")
if hashlib.sha256(spec).hexdigest() != payload.get("spec_sha"):
    raise SystemExit("spec_sha must match the SHA-256 of the decoded OpenAPI document")
Path(SPEC_PATH).write_bytes(spec)
