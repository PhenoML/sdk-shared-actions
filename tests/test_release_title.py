import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "sdk-automation/run.py"


@pytest.mark.parametrize(
    "sdk,title,paths,body,allowed",
    [
        (
            "go",
            "fix(ci): upgrade action",
            [".github/workflows/generate.yml"],
            "",
            False,
        ),
        ("go", "docs: clarify tooling", ["README.md"], "", False),
        ("python", "docs: clarify tooling", ["README.md"], "", False),
        ("go", "chore!: breaking", ["tools/go.mod"], "", False),
        ("go", "chore(ci)!: breaking", ["tools/go.mod"], "", False),
        ("python", "ci: upgrade action", [".github/workflows/ci.yml"], "", True),
        ("go", "chore(spec): sync contract", ["api/openapi.yaml"], "", True),
        ("go", "fix: deflake client test", ["phenostore/client_test.go"], "", False),
        ("python", "fix: deflake client test", ["tests/test_client.py"], "", False),
        ("go", "fix: update generator", ["oapi-codegen.yaml"], "", False),
        ("python", "fix: update generator", ["openapi-python-client.yaml"], "", False),
        ("go", "fix: upgrade runtime", ["go.sum", "tools/go.mod"], "", True),
        (
            "python",
            "fix: upgrade runtime",
            ["pyproject.toml", "tools/uv.lock"],
            "",
            True,
        ),
        (
            "go",
            "fix: rename SDK code",
            ["examples/new.go", "phenostore/old.go"],
            "",
            True,
        ),
        (
            "go",
            "chore: refresh tooling",
            ["tools/go.mod"],
            "BEGIN_COMMIT_OVERRIDE\nfix: refresh tooling\nEND_COMMIT_OVERRIDE",
            False,
        ),
        ("go", "chore: refresh tooling", ["tools/go.mod"], "Release-As: 2.0.0", False),
        (
            "go",
            "chore: refresh tooling",
            ["tools/go.mod"],
            "BREAKING CHANGE: removed",
            False,
        ),
    ],
)
def test_title(tmp_path, sdk_policy, sdk, title, paths, body, allowed):
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    policy = sdk_policy(tmp_path, sdk)
    subprocess.run(["git", "-C", str(tmp_path), "add", str(policy)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.test",
            "commit",
            "--quiet",
            "-m",
            "Add SDK policy",
        ],
        check=True,
    )
    gh = tmp_path / "gh"
    gh.write_text('#!/bin/sh\nprintf "%s\\n" "$FILES"\n')
    gh.chmod(0o755)
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps({"pull_request": {"number": 1, "title": title, "body": body}})
    )
    env = dict(
        os.environ,
        FILES="\n".join(json.dumps(path) for path in paths),
        GITHUB_EVENT_PATH=str(event),
        GITHUB_REPOSITORY="example/sdk",
        PATH=f"{tmp_path}:{os.environ['PATH']}",
    )
    result = subprocess.run(
        ["python3", SCRIPT, "check-title"],
        check=False,
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    if allowed:
        assert result.returncode == 0, result.stderr
    else:
        assert result.returncode == 1, result.stderr
        assert "::error::Internal-only SDK changes" in result.stdout, result.stderr
