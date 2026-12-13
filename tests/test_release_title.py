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
            "flat",
            "fix(ci): upgrade action",
            [".github/workflows/generate.yml"],
            "",
            False,
        ),
        ("flat", "docs: clarify tooling", ["README.md"], "", False),
        ("nested", "docs: clarify tooling", ["README.md"], "", False),
        ("flat", "chore!: breaking", ["generator/options.cfg"], "", False),
        ("flat", "chore(ci)!: breaking", ["generator/options.cfg"], "", False),
        ("nested", "ci: upgrade action", [".github/workflows/ci.yml"], "", True),
        ("flat", "chore(spec): sync contract", ["api/openapi.yaml"], "", True),
        ("flat", "fix: deflake client test", ["product/client_test.src"], "", False),
        ("nested", "fix: deflake client test", ["qa/client_test.src"], "", False),
        ("flat", "fix: update generator", ["generator-config.yml"], "", False),
        ("nested", "fix: update generator", ["client-config.yml"], "", False),
        (
            "flat",
            "fix: upgrade runtime",
            ["runtime.lock", "generator/options.cfg"],
            "",
            True,
        ),
        (
            "nested",
            "fix: upgrade runtime",
            ["package.toml", "generator/tooling.lock"],
            "",
            True,
        ),
        (
            "flat",
            "fix: rename SDK code",
            ["samples/new.go", "product/old.go"],
            "",
            True,
        ),
        (
            "flat",
            "chore: refresh tooling",
            ["generator/options.cfg"],
            "BEGIN_COMMIT_OVERRIDE\nfix: refresh tooling\nEND_COMMIT_OVERRIDE",
            False,
        ),
        (
            "flat",
            "chore: refresh tooling",
            ["generator/options.cfg"],
            "Release-As: 2.0.0",
            False,
        ),
        (
            "flat",
            "chore: refresh tooling",
            ["generator/options.cfg"],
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
