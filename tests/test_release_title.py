import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check-sdk-release-title/check.cjs"


@pytest.mark.parametrize(
    "title,paths,allowed",
    [
        ("fix(ci): upgrade action", ".github/workflows/generate.yml", False),
        ("feat: regenerate SDK", "api/openapi.yaml", False),
        ("chore!: breaking", "tools/go.mod", False),
        ("perf: speed up the generator", "tools/go.mod", False),
        ("deps: upgrade the generator", "tools/go.mod", True),
        ("revert: restore the old workflow", ".github/workflows/ci.yml", False),
        ("docs: clarify tooling", "README.md", True),
        ("ci: upgrade action", ".github/workflows/ci.yml", True),
        ("chore: sync contract", "api/openapi.yaml", True),
    ],
)
def test_title(tmp_path, title, paths, allowed):
    check_title(tmp_path, title, paths, allowed)


@pytest.mark.parametrize(
    "paths", ["api/openapi.yaml\nphenostore/gen/client.py", "go.mod\ntools/go.mod"]
)
def test_sdk_changes_skip_release_please(tmp_path, paths):
    check_title(
        tmp_path, "feat!: support new endpoint", paths, True, internal_only=False
    )


@pytest.mark.parametrize("title", ["docs: clarify tooling", "deps: upgrade tooling"])
def test_python_release_types(tmp_path, title):
    check_title(tmp_path, title, "README.md", False, sdk="python")


def test_consumer_controls_which_go_tests_are_internal(tmp_path):
    check_title(
        tmp_path,
        "fix: deflake client test",
        "phenostore/client_test.go",
        True,
        internal_only=False,
    )
    check_title(
        tmp_path,
        "fix: deflake client test",
        "phenostore/client_test.go",
        False,
        internal_paths="**/*_test.go",
    )


def test_commit_override(tmp_path):
    check_title(
        tmp_path,
        "chore: refresh tooling",
        "tools/go.mod",
        False,
        body="BEGIN_COMMIT_OVERRIDE\nfix: refresh tooling\nEND_COMMIT_OVERRIDE",
    )


def check_title(
    tmp_path,
    title,
    paths,
    allowed,
    *,
    sdk="go",
    body="",
    internal_paths=".github/**\napi/openapi.yaml\ntools/**\n**/*.md",
    internal_only=True,
):
    gh = tmp_path / "gh"
    gh.write_text('#!/bin/sh\nprintf "%s\\n" "$FILES"\n')
    gh.chmod(0o755)
    event = tmp_path / "event.json"
    (tmp_path / "release-please-config.json").write_text(
        json.dumps({"packages": {".": {"release-type": sdk}}})
    )
    (tmp_path / ".release-please-manifest.json").write_text('{".": "0.1.0"}')
    event.write_text(
        json.dumps(
            {
                "pull_request": {
                    "number": 1,
                    "title": title,
                    "body": body,
                    "base": {"ref": "main"},
                }
            }
        )
    )
    output = tmp_path / "github-output"
    env = dict(
        os.environ,
        INTERNAL_PATHS=internal_paths,
        RELEASE_PLEASE_DIRECTORY=os.environ.get(
            "RELEASE_PLEASE_DIRECTORY", str(SCRIPT.parent.parent)
        ),
        FILES="\n".join(json.dumps(path) for path in paths.splitlines()),
        GITHUB_EVENT_PATH=str(event),
        GITHUB_OUTPUT=str(output),
        GITHUB_REPOSITORY="example/sdk",
        PATH=f"{tmp_path}:{os.environ['PATH']}",
    )
    output.write_text("")
    filtered = subprocess.run(
        ["node", SCRIPT, "--paths"],
        env=dict(env, RELEASE_PLEASE_DIRECTORY=str(tmp_path / "missing")),
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )
    assert filtered.returncode == 0, filtered.stderr
    assert output.read_text() == f"internal={str(internal_only).lower()}\n"
    if not internal_only:
        return

    result = subprocess.run(
        ["node", SCRIPT],
        env=env,
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )
    if allowed:
        assert result.returncode == 0, result.stderr
    else:
        assert result.returncode == 1, result.stderr
        assert "::error::Only internal SDK files changed." in result.stdout, (
            result.stderr
        )
