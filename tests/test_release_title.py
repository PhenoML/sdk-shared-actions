import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check-sdk-release-title/check.sh"


@pytest.mark.parametrize(
    "title,paths,allowed",
    [
        ("fix(ci): upgrade action", ".github/workflows/generate.yml", False),
        ("feat: regenerate SDK", "api/openapi.yaml", False),
        ("chore!: breaking", "tools/go.mod", False),
        ("ci: upgrade action", ".github/workflows/ci.yml", True),
        ("chore: sync contract", "api/openapi.yaml", True),
        (
            "feat!: support new endpoint",
            "api/openapi.yaml\nphenostore/gen/client.py",
            True,
        ),
        ("fix: upgrade runtime", "go.mod\ntools/go.mod", True),
    ],
)
def test_title(tmp_path, title, paths, allowed):
    gh = tmp_path / "gh"
    gh.write_text('#!/bin/sh\necho "$FILES"\n')
    gh.chmod(0o755)
    env = dict(
        os.environ,
        PR_NUMBER="1",
        PR_TITLE=title,
        FILES=paths,
        GITHUB_REPOSITORY="example/sdk",
        PATH=f"{tmp_path}:{os.environ['PATH']}",
    )
    result = subprocess.run(["bash", SCRIPT], env=env, check=False)
    assert (result.returncode == 0) == allowed
