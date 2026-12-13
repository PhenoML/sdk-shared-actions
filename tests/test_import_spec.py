"""Exercise legacy and compressed upstream spec imports without running generation."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "sdk-automation/import-spec.py"
SPEC = b"openapi: 3.0.0\n"


@pytest.fixture
def importing(tmp_path):
    spec_file = tmp_path / "api/openapi.yaml"
    spec_file.parent.mkdir()
    spec_file.write_bytes(b"original\n")

    def run(payload=None, *, event_name="repository_dispatch", **settings):
        event = tmp_path / "event.json"
        data = {
            "spec_b64": payload,
            "spec_sha": hashlib.sha256(SPEC).hexdigest(),
            **settings,
        }
        event.write_text(
            json.dumps({"client_payload": data} if payload is not None else {})
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=tmp_path,
            check=False,
            env={
                **os.environ,
                "GITHUB_EVENT_NAME": event_name,
                "GITHUB_EVENT_PATH": str(event),
            },
            capture_output=True,
            text=True,
        )
        return result, spec_file.read_bytes()

    return run


def test_manual_dispatch_preserves_committed_spec(importing):
    result, spec = importing(event_name="workflow_dispatch")
    assert result.returncode == 0, result.stderr
    assert spec == b"original\n"


def test_repository_dispatch_requires_payload(importing):
    result, spec = importing()
    assert result.returncode != 0
    assert "repository_dispatch must include an OpenAPI client_payload" in result.stderr
    assert spec == b"original\n"


@pytest.mark.parametrize("encoding", [None, "", "base64", "gzip+base64"])
def test_import_spec(importing, encoding):
    data = gzip.compress(SPEC) if encoding == "gzip+base64" else SPEC
    settings = {} if encoding is None else {"spec_encoding": encoding}
    result, spec = importing(base64.b64encode(data).decode(), **settings)
    assert result.returncode == 0, result.stderr
    assert spec == SPEC


@pytest.mark.parametrize(
    ("payload", "settings"),
    [
        ("", {}),
        (base64.b64encode(SPEC).decode(), {"spec_sha": "a" * 64}),
        (base64.b64encode(SPEC).decode(), {"spec_sha": "deadbeef"}),
        (
            base64.b64encode(gzip.compress(SPEC)).decode(),
            {"spec_encoding": "gzip+base64", "spec_sha": "0" * 64},
        ),
        ("invalid!", {}),
        (base64.b64encode(SPEC).decode(), {"spec_sha": ""}),
        (base64.b64encode(SPEC).decode(), {"spec_sha": "../../escape"}),
        (base64.b64encode(SPEC).decode(), {"spec_sha": "a" * 65}),
        (base64.b64encode(SPEC).decode(), {"spec_encoding": "unknown"}),
        (base64.b64encode(SPEC).decode(), {"spec_encoding": "gzip+base64"}),
        (
            base64.b64encode(gzip.compress(b"")).decode(),
            {"spec_encoding": "gzip+base64"},
        ),
        (
            base64.b64encode(gzip.compress(SPEC)[:-4]).decode(),
            {"spec_encoding": "gzip+base64"},
        ),
    ],
)
def test_invalid_payload_preserves_committed_spec(importing, payload, settings):
    result, spec = importing(payload, **settings)
    assert result.returncode != 0
    assert spec == b"original\n"
