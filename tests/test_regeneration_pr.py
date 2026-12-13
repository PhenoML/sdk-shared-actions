"""Run the publishing script against a local Git remote and a fake GitHub CLI."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "publish-sdk-regeneration/open-regeneration-pr.sh"
)


def git(directory, *args):
    return subprocess.run(
        ["git", "-C", str(directory), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def publishing(tmp_path, sdk_policy):
    remote, checkout = tmp_path / "remote.git", tmp_path / "checkout"
    subprocess.run(
        ["git", "init", "--bare", "--initial-branch=main", str(remote)],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "clone", str(remote), str(checkout)], check=True, capture_output=True
    )
    git(checkout, "config", "user.name", "Test")
    git(checkout, "config", "user.email", "test@example.test")
    for name in [
        "api/openapi.yaml",
        "product/generated/contract.src",
        "product/main.src",
        "qa/client_test.src",
        "samples/basic.example",
        "README.md",
        ".github/workflows/ci.yml",
    ]:
        target = checkout / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("original\n")
    sdk_policy(checkout, "nested")
    git(checkout, "add", ".")
    git(checkout, "commit", "-m", "initial")
    git(checkout, "push", "origin", "main")

    fake_bin, calls = tmp_path / "bin", tmp_path / "gh-calls.jsonl"
    fake_bin.mkdir()
    fake_gh = fake_bin / "gh"
    fake_gh.write_text(
        f"#!{sys.executable}\n"
        + """
import json
import os
import sys
from pathlib import Path
args = sys.argv[1:]
entry = {"args": args}
if "--body-file" in args:
    entry["body"] = Path(args[args.index("--body-file") + 1]).read_text()
with Path(os.environ["TEST_GH_CALLS"]).open("a") as stream:
    stream.write(json.dumps(entry) + "\\n")
if args[:2] == ["pr", os.environ.get("TEST_GH_FAIL", "")]:
    raise SystemExit(1)
if args[:2] == ["pr", "list"]:
    print(os.environ.get("TEST_PR_NUMBER", ""))
"""
    )
    fake_gh.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "MODE": "regeneration",
        "GH_REPO": "example/sdk",
        "GH_TOKEN": "fake-test-token",
        "GITHUB_EVENT_NAME": "repository_dispatch",
        "SPEC_SHA": "deadbeef",
        "PHENOSTORE_SHA": "deadbeef" * 5,
        "UPSTREAM_PR_TITLE": "feat: confidential canary",
        "PR_METADATA": "",
        "TEST_GH_CALLS": str(calls),
    }

    class Publishing:
        def configure(self, sdk):
            sdk_policy(checkout, sdk)
            if git(
                checkout, "status", "--porcelain", "--", ".github/sdk-automation.json"
            ):
                git(checkout, "add", ".github/sdk-automation.json")
                git(checkout, "commit", "-m", "Configure SDK")

        def run(self, *args, **settings):
            return subprocess.run(
                ["bash", str(SCRIPT), *args],
                cwd=checkout,
                check=False,
                env={
                    key: value
                    for key, value in {**env, **settings}.items()
                    if value is not None
                },
                capture_output=True,
                text=True,
            )

        def change(self):
            (checkout / "api/openapi.yaml").write_text("updated spec\n")
            (checkout / "product/generated/contract.src").write_text("updated client\n")
            (checkout / "README.md").write_text("unrelated change\n")

        def calls(self):
            return [json.loads(line) for line in calls.read_text().splitlines()]

        def remote_branch(self):
            return git(remote, "rev-parse", "--verify", "refs/heads/sdk/regenerate")

        def check(self, **settings):
            output = tmp_path / "github-output"
            output.write_text("")
            result = self.run("--check", GITHUB_OUTPUT=str(output), **settings)
            assert result.returncode == 0, result.stderr
            return dict(line.split("=", 1) for line in output.read_text().splitlines())

    context = Publishing()
    context.checkout, context.remote = checkout, remote
    return context


def metadata(title, **overrides):
    return json.dumps(
        {
            "title": title,
            "summary": "Update conditional FHIR requests.",
            "changelog": ["Update how the SDK parses a conditional response."],
            "migration": "",
            **overrides,
        }
    )


def test_no_changes_does_not_push_or_open_a_pr(publishing):
    result = publishing.run()
    assert result.returncode == 0, result.stderr
    assert "already match main" in result.stdout
    assert [entry["args"][1] for entry in publishing.calls()] == ["list"]
    assert git(publishing.remote, "branch", "--list", "sdk/regenerate") == ""


def test_no_changes_closes_an_obsolete_pr(publishing):
    result = publishing.run(TEST_PR_NUMBER="42")
    assert result.returncode == 0, result.stderr
    assert publishing.calls()[-1]["args"] == [
        "pr",
        "close",
        "42",
        "--repo",
        "example/sdk",
    ]
    assert git(publishing.remote, "branch", "--list", "sdk/regenerate") == ""


@pytest.mark.parametrize("event", ["workflow_dispatch", None])
def test_no_changes_without_upstream_spec_preserves_pending_pr(publishing, event):
    publishing.change()
    result = publishing.run()
    assert result.returncode == 0, result.stderr
    upstream_sha = publishing.remote_branch()
    git(publishing.checkout, "switch", "main")
    previous_calls = len(publishing.calls())

    result = publishing.run(
        GITHUB_EVENT_NAME=event, TEST_PR_NUMBER="42", SPEC_SHA="", PHENOSTORE_SHA=""
    )

    assert result.returncode == 0, result.stderr
    assert "already match main" in result.stdout
    assert publishing.remote_branch() == upstream_sha
    assert [entry["args"][1] for entry in publishing.calls()[previous_calls:]] == [
        "list"
    ]


@pytest.mark.parametrize("event", ["repository_dispatch", "workflow_dispatch"])
def test_create_pr_commits_only_generated_changes(publishing, event):
    original_main = git(publishing.remote, "rev-parse", "main")
    publishing.change()
    result = publishing.run(GITHUB_EVENT_NAME=event)
    assert result.returncode == 0, result.stderr
    assert git(publishing.remote, "rev-parse", "main") == original_main
    assert (
        git(publishing.remote, "show", "sdk/regenerate:api/openapi.yaml")
        == "updated spec"
    )
    assert (
        git(publishing.remote, "show", "sdk/regenerate:product/generated/contract.src")
        == "updated client"
    )
    assert git(publishing.remote, "show", "sdk/regenerate:README.md") == "original"
    request = publishing.calls()[-1]
    assert request["args"][:2] == ["pr", "create"]
    assert request["args"][request["args"].index("--head") + 1] == "sdk/regenerate"
    if event == "repository_dispatch":
        digest = hashlib.sha256(b"updated spec\n").hexdigest()
        assert f"OpenAPI spec SHA-256 `{digest}`" in request["body"]
    else:
        assert "Regenerated from the committed OpenAPI spec." in request["body"]
    assert "deadbeef" not in request["body"]
    assert "confidential canary" not in json.dumps(request)
    assert "--draft" in request["args"]


def test_update_existing_pr(publishing):
    publishing.change()
    assert publishing.run().returncode == 0
    git(publishing.checkout, "switch", "main")
    publishing.change()
    (publishing.checkout / "api/openapi.yaml").write_text("newer spec\n")
    result = publishing.run(
        TEST_PR_NUMBER="42",
        GITHUB_EVENT_NAME="repository_dispatch",
        PR_METADATA=metadata("fix: correct response parsing"),
    )
    assert result.returncode == 0, result.stderr
    assert (
        git(publishing.remote, "show", "sdk/regenerate:api/openapi.yaml")
        == "newer spec"
    )
    assert (
        sum(entry["args"][:2] == ["pr", "create"] for entry in publishing.calls()) == 1
    )
    request = publishing.calls()[-1]
    assert request["args"][:3] == ["pr", "edit", "42"]
    assert hashlib.sha256(b"newer spec\n").hexdigest() in request["body"]
    assert "--draft" not in request["args"]
    assert request["args"][request["args"].index("--title") + 1] == (
        "fix: correct response parsing"
    )
    assert git(publishing.remote, "log", "-1", "--format=%s", "sdk/regenerate") == (
        "fix: correct response parsing"
    )


def test_fallback_updates_existing_pr_without_changing_draft_status(publishing):
    publishing.change()
    result = publishing.run(TEST_PR_NUMBER="42")
    assert result.returncode == 0, result.stderr
    assert publishing.calls()[-1]["args"][:3] == ["pr", "edit", "42"]
    assert "--draft" not in publishing.calls()[-1]["args"]


def test_validated_wrapper_adaptations_are_committed(publishing):
    publishing.change()
    wrapper_paths = [
        "product/main.src",
        "qa/client_test.src",
        "samples/basic.example",
        "README.md",
    ]
    for name in wrapper_paths:
        (publishing.checkout / name).write_text("adapted\n")
    (publishing.checkout / "qa/contract_test.src").write_text(
        "new regression coverage\n"
    )
    (publishing.checkout / ".github/workflows/ci.yml").write_text(
        "unrelated workflow change\n"
    )

    result = publishing.run(INCLUDE_WRAPPER_CHANGES="true")
    assert result.returncode == 0, result.stderr
    for name in wrapper_paths:
        assert git(publishing.remote, "show", f"sdk/regenerate:{name}") == "adapted"
    assert git(publishing.remote, "show", "sdk/regenerate:qa/contract_test.src") == (
        "new regression coverage"
    )
    assert (
        git(publishing.remote, "show", "sdk/regenerate:.github/workflows/ci.yml")
        == "original"
    )


def test_wrapper_adaptations_require_explicit_inclusion(publishing):
    publishing.change()
    (publishing.checkout / "product/main.src").write_text("unvalidated adaptation\n")
    result = publishing.run(INCLUDE_WRAPPER_CHANGES="false")
    assert result.returncode == 0, result.stderr
    assert (
        git(publishing.remote, "show", "sdk/regenerate:product/main.src") == "original"
    )


def test_excluded_test_adaptation_uses_internal_metadata(publishing):
    publishing.configure("flat")
    test = publishing.checkout / "product/client_test.src"
    test.write_text("updated tests\n")
    selected = publishing.check(INCLUDE_WRAPPER_CHANGES="true")
    assert selected["changed"] == "true"
    assert selected["classify"] == "false"
    assert git(
        publishing.checkout, "show", f"{selected['tree']}:product/client_test.src"
    ) == ("updated tests")
    result = publishing.run(
        INCLUDE_WRAPPER_CHANGES="true",
        VALIDATED_TREE=selected["tree"],
        UPSTREAM_PR_TITLE="fix: change an upstream endpoint",
    )
    assert result.returncode == 0, result.stderr
    request = publishing.calls()[-1]
    title = "chore: update internal SDK files"
    assert request["args"][request["args"].index("--title") + 1] == title
    assert git(publishing.remote, "log", "-1", "--format=%s", "sdk/regenerate") == title
    assert (
        "Publish internal changes from the validated Flat SDK regeneration."
        in request["body"]
    )
    assert "change an upstream endpoint" not in request["body"]
    assert "--draft" not in request["args"]


@pytest.mark.parametrize(
    "field,value,error",
    [
        ("generated", "product/generated/*", "generated must be an array"),
        ("adaptation", {"include": ["product/*"], "tools": ["*"]}, "command names"),
        ("release", {"include": ["product/*"], "exlcude": []}, "unknown fields"),
    ],
)
def test_invalid_committed_policy_rejects_publication(publishing, field, value, error):
    root = publishing.checkout
    policy = root / ".github/sdk-automation.json"
    settings = json.loads(policy.read_text())
    settings[field] = value
    policy.write_text(json.dumps(settings))
    git(root, "add", str(policy))
    git(root, "commit", "-m", "Malform SDK policy")
    publishing.change()

    result = publishing.run()
    assert result.returncode != 0
    assert error in result.stderr
    assert git(root, "diff", "--cached", "--name-only") == ""


def test_lookup_failure_does_not_push(publishing):
    publishing.change()
    result = publishing.run(TEST_GH_FAIL="list")
    assert result.returncode != 0
    assert git(publishing.remote, "branch", "--list", "sdk/regenerate") == ""


def test_pr_creation_failure_is_reported_and_can_be_retried(publishing):
    publishing.change()
    assert publishing.run(TEST_GH_FAIL="create").returncode != 0
    publishing.remote_branch()  # The push succeeded before the API failure.
    git(publishing.checkout, "switch", "main")
    publishing.change()
    result = publishing.run()
    assert result.returncode == 0, result.stderr
    assert publishing.calls()[-1]["args"][:2] == ["pr", "create"]


def test_concurrent_branch_update_is_not_overwritten(publishing):
    publishing.change()
    assert publishing.run().returncode == 0
    previous = publishing.remote_branch()
    (publishing.checkout / "api/openapi.yaml").write_text("concurrent edit\n")
    git(publishing.checkout, "add", "api/openapi.yaml")
    git(publishing.checkout, "commit", "-m", "concurrent change")
    concurrent = git(publishing.checkout, "rev-parse", "HEAD")
    git(publishing.checkout, "push", "origin", "sdk/regenerate")
    git(publishing.remote, "update-ref", "refs/heads/sdk/regenerate", previous)
    git(publishing.checkout, "switch", "main")
    publishing.change()
    # Advance the remote after the script reads its lease, during git commit.
    hook = publishing.checkout / ".git/hooks/pre-commit"
    hook.write_text(
        '#!/bin/sh\nexec git --git-dir="$TEST_REMOTE" update-ref '
        'refs/heads/sdk/regenerate "$TEST_CONCURRENT_SHA"\n'
    )
    hook.chmod(0o755)
    result = publishing.run(
        TEST_PR_NUMBER="42",
        TEST_REMOTE=str(publishing.remote),
        TEST_CONCURRENT_SHA=concurrent,
    )
    assert result.returncode != 0
    assert publishing.remote_branch() == concurrent
    assert publishing.calls()[-1]["args"][:2] == ["pr", "list"]


@pytest.mark.parametrize(
    "title",
    [
        "feat: add Encounter support",
        "feat!: remove obsolete resource exports",
        "fix: preserve empty Bundle responses",
        "chore: refresh generated documentation",
        "feat(patients): add search",
        "feat(patients)!: remove legacy search",
        "fix(bundle): preserve empty responses",
        "chore(docs): refresh generated documentation",
    ],
)
def test_classified_metadata_is_used_for_commit_and_pr(publishing, title):
    publishing.change()
    selected = publishing.check()
    assert selected["changed"] == "true"
    migration = (
        "Call `update_by_search` with the original arguments."
        if title.split(": ", 1)[0].endswith("!")
        else ""
    )
    result = publishing.run(
        VALIDATED_TREE=selected["tree"],
        PR_METADATA=metadata(title, migration=migration),
    )
    assert result.returncode == 0, result.stderr
    assert git(publishing.remote, "log", "-1", "--format=%s", "sdk/regenerate") == title
    request = publishing.calls()[-1]
    assert request["args"][request["args"].index("--title") + 1] == title
    assert "--draft" not in request["args"]
    assert "## Summary\n\nUpdate conditional FHIR requests." in request["body"]
    assert (
        "## Changelog\n\n- Update how the SDK parses a conditional response."
        in request["body"]
    )
    assert ("## Migration" in request["body"]) == bool(migration)
    assert migration in request["body"]
    assert "- [x] SDK validation passed before publication." in request["body"]
    assert (
        "Use the reviewed Conventional Commit PR title as the squash commit subject."
        in request["body"]
    )


@pytest.mark.parametrize(
    "title",
    [
        None,
        "",
        "\n",
        "feat:",
        "fix:  two spaces",
        "fix!: unsupported breaking prefix",
        "chore!: unsupported breaking prefix",
        "docs: unsupported prefix",
        "feat: " + "x" * 67,
        "fix: first line\nchore: second line",
        "fix: control\rcharacter",
    ],
)
def test_missing_or_invalid_title_uses_public_diff_in_draft(publishing, title):
    publishing.change()
    result = publishing.run(
        PR_METADATA=metadata(title),
    )
    assert result.returncode == 0, result.stderr
    fallback = "chore: review Nested SDK regeneration"
    assert (
        git(publishing.remote, "log", "-1", "--format=%s", "sdk/regenerate") == fallback
    )
    request = publishing.calls()[-1]
    assert request["args"][request["args"].index("--title") + 1] == fallback
    assert "--draft" in request["args"]
    assert "Review the regenerated Nested SDK" in request["body"]
    assert "## Changelog" in request["body"]
    assert "confidential canary" not in json.dumps(request)
    assert "api/openapi.yaml" in request["body"]
    assert "Automatic release classification was unavailable" in request["body"]
    assert "::warning::" in result.stdout


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "not JSON",
        '{"title":"feat: partial response"}',
        metadata("feat!: remove the method"),
        metadata("feat(patients)!: remove the method"),
        metadata("fix(patients)!: remove the method", migration="Use search instead."),
        metadata("feat: add the method", changelog=[]),
    ],
)
def test_unusable_metadata_opens_a_draft(publishing, payload):
    publishing.change()
    result = publishing.run(PR_METADATA=payload)
    assert result.returncode == 0, result.stderr
    assert git(publishing.remote, "log", "-1", "--format=%s", "sdk/regenerate") == (
        "chore: review Nested SDK regeneration"
    )
    assert "--draft" in publishing.calls()[-1]["args"]


@pytest.mark.parametrize("existing_pr", ["", "42"])
def test_metadata_only_is_a_noop(publishing, existing_pr):
    result = publishing.run(
        TEST_PR_NUMBER=existing_pr,
        PR_METADATA=metadata("feat: this must not create a PR"),
    )
    assert result.returncode == 0, result.stderr
    assert "already match main" in result.stdout
    assert [entry["args"][1] for entry in publishing.calls()] == (
        ["list", "close"] if existing_pr else ["list"]
    )
    assert git(publishing.remote, "branch", "--list", "sdk/regenerate") == ""


def test_check_noop_ignores_metadata(publishing):
    selected = publishing.check(PR_METADATA=metadata("feat: stale classification"))
    assert selected == {
        "tree": git(publishing.checkout, "rev-parse", "HEAD^{tree}"),
        "changed": "false",
        "classify": "false",
    }


@pytest.mark.parametrize(
    ("path", "include_wrapper"),
    [
        ("api/openapi.yaml", "false"),
        ("product/generated/contract.src", "false"),
        ("product/main.src", "true"),
        ("qa/contract_test.src", "true"),
    ],
)
def test_metadata_step_cannot_change_validated_files(publishing, path, include_wrapper):
    publishing.change()
    selected = publishing.check(INCLUDE_WRAPPER_CHANGES=include_wrapper)
    (publishing.checkout / path).write_text("unvalidated edit\n")
    result = publishing.run(
        VALIDATED_TREE=selected["tree"],
        INCLUDE_WRAPPER_CHANGES=include_wrapper,
        PR_METADATA=metadata("fix: plausible title"),
    )
    assert result.returncode != 0
    assert "differ from the validated diff" in result.stderr
    assert git(publishing.remote, "branch", "--list", "sdk/regenerate") == ""


def test_metadata_step_cannot_delete_validated_files(publishing):
    publishing.change()
    selected = publishing.check()
    (publishing.checkout / "product/generated/contract.src").unlink()
    result = publishing.run(VALIDATED_TREE=selected["tree"])
    assert result.returncode != 0
    assert "differ from the validated diff" in result.stderr
    assert git(publishing.remote, "branch", "--list", "sdk/regenerate") == ""


def test_pre_staged_unselected_changes_are_excluded(publishing):
    publishing.change()
    git(publishing.checkout, "add", "README.md")
    selected = publishing.check()
    (publishing.checkout / ".github/workflows/ci.yml").write_text(
        "unvalidated workflow\n"
    )
    git(publishing.checkout, "add", ".github/workflows/ci.yml")
    result = publishing.run(VALIDATED_TREE=selected["tree"])
    assert result.returncode == 0, result.stderr
    assert git(publishing.remote, "show", "sdk/regenerate:README.md") == "original"
    assert (
        git(publishing.remote, "show", "sdk/regenerate:.github/workflows/ci.yml")
        == "original"
    )


@pytest.mark.parametrize("sdk", ["nested", "flat"])
def test_contract_only_skips_claude_and_cannot_release(publishing, sdk):
    (publishing.checkout / "api/openapi.yaml").write_text("header documentation\n")
    publishing.configure(sdk)
    selected = publishing.check()
    assert selected["classify"] == "false"
    result = publishing.run(PR_METADATA=metadata("feat: misleading feature"))
    assert result.returncode == 0, result.stderr
    assert git(publishing.remote, "log", "-1", "--format=%s", "sdk/regenerate") == (
        "chore: sync the upstream OpenAPI contract"
    )
    assert "--draft" not in publishing.calls()[-1]["args"]
    assert "confidential canary" not in json.dumps(publishing.calls())


def test_manual_changes_preserve_pending_upstream_pr(publishing):
    publishing.change()
    result = publishing.run(TEST_PR_NUMBER="42", GITHUB_EVENT_NAME="workflow_dispatch")
    assert result.returncode != 0
    assert [entry["args"][1] for entry in publishing.calls()] == ["list"]
    assert git(publishing.remote, "branch", "--list", "sdk/regenerate") == ""


def test_concurrent_branch_creation_is_not_overwritten(publishing):
    publishing.change()
    main = git(publishing.remote, "rev-parse", "main")
    hook = publishing.checkout / ".git/hooks/pre-commit"
    hook.write_text(
        '#!/bin/sh\nexec git --git-dir="$TEST_REMOTE" update-ref '
        'refs/heads/sdk/regenerate "$TEST_CONCURRENT_SHA"\n'
    )
    hook.chmod(0o755)
    result = publishing.run(
        TEST_REMOTE=str(publishing.remote), TEST_CONCURRENT_SHA=main
    )
    assert result.returncode != 0
    assert publishing.remote_branch() == main


@pytest.mark.parametrize(
    ("sdk", "release_change"),
    [
        ("nested", None),
        ("nested", "generated-client"),
        ("flat", None),
        ("flat", "generated-client"),
        ("flat", "runtime-lockfile"),
    ],
)
def test_maintenance(publishing, sdk, release_change):
    publishing.configure(sdk)
    settings = {
        "MODE": "maintenance",
        "INCLUDE_WRAPPER_CHANGES": "true",
        "GITHUB_RUN_ID": "7",
        "GITHUB_RUN_ATTEMPT": "1",
    }
    root = publishing.checkout
    (root / "generator").mkdir()
    paths = (
        [
            "generator/options.cfg",
            "generator/versions.lock",
            "runtime.manifest",
            "runtime.lock",
            "product/generated/client.gen",
        ]
        if sdk == "flat"
        else [
            "generator/options.toml",
            "generator/tooling.lock",
            "product/generated/contract.src",
        ]
    )
    for path in paths:
        (root / path).write_text("original\n")
    git(root, "add", ".")
    git(root, "commit", "-m", "seed maintenance")
    assert publishing.run(**settings).returncode == 0
    (root / paths[0]).write_text("upgrade\n")
    (root / "README.md").write_text("unrelated\n")
    if release_change == "generated-client":
        (root / paths[-1]).write_text("changed\n")
    elif release_change == "runtime-lockfile":
        (root / "runtime.lock").write_text("changed\n")
    selected = publishing.check(**settings)
    classify = release_change is not None
    assert selected["classify"] == str(classify).lower()
    result = publishing.run(
        **settings,
        VALIDATED_TREE=selected["tree"],
        PR_METADATA=metadata("fix: support updated response"),
    )
    assert result.returncode == 0, result.stderr
    branch = "maintenance/generator-7-1"
    title = git(publishing.remote, "log", "-1", "--format=%s", branch)
    assert title.startswith("fix:" if classify else "chore:")
    assert git(publishing.remote, "show", f"{branch}:api/openapi.yaml") == "original"
    assert git(publishing.remote, "show", f"{branch}:README.md") == "original"


@pytest.mark.parametrize(
    "sdk,path,allowed",
    [
        ("flat", "product/generated/aliases.src", True),
        ("flat", "product/generated/client.gen", False),
        ("flat", "product/client_test.src", True),
        ("nested", "product/generated/contract.src", False),
        ("nested", "qa/extra_test.src", True),
        ("nested", "api/openapi.yaml", False),
        ("nested", ".github/workflows/ci.yml", False),
        ("nested", "package.lock", False),
    ],
)
def test_adaptation_guard(publishing, tmp_path, sdk, path, allowed):
    guard = SCRIPT.parents[1] / "adapt-generated-sdk/guard.sh"
    output = tmp_path / "snapshot"
    publishing.configure(sdk)
    env = dict(os.environ, GITHUB_OUTPUT=str(output))
    publishing.change()
    subprocess.run(
        ["bash", guard, "snapshot"], cwd=publishing.checkout, env=env, check=True
    )
    (publishing.checkout / path).write_text("edited by adaptation\n")
    env["BEFORE"] = next(
        line.removeprefix("tree=")
        for line in output.read_text().splitlines()
        if line.startswith("tree=")
    )
    result = subprocess.run(
        ["bash", guard, "verify"], check=False, cwd=publishing.checkout, env=env
    )
    assert (result.returncode == 0) == allowed


@pytest.mark.parametrize("sdk", ["flat", "nested"])
def test_claude_config_uses_shared_identifiers_and_committed_rule(
    publishing, tmp_path, sdk
):
    publishing.configure(sdk)
    (publishing.checkout / ".github/sdk-automation.json").write_text("{}")
    output = tmp_path / "outputs"
    automation = SCRIPT.parents[1] / "sdk-automation"
    subprocess.run(
        [sys.executable, automation / "run.py", "claude-config"],
        cwd=publishing.checkout,
        env=dict(os.environ, GITHUB_OUTPUT=str(output)),
        check=True,
    )
    values = dict(line.split("=", 1) for line in output.read_text().splitlines())
    assert values.pop("federation_rule_id") == f"fdrl_{sdk.title()}"
    assert values.pop("tools")
    assert values == json.loads((automation / "oidc.json").read_text())


@pytest.mark.parametrize("rule", [None, "", "wrong", "fdrl_Test\nother=value"])
def test_invalid_federation_rule_fails_policy_validation(publishing, rule):
    path = publishing.checkout / ".github/sdk-automation.json"
    policy = json.loads(path.read_text())
    policy["federation_rule_id"] = rule
    path.write_text(json.dumps(policy))
    git(publishing.checkout, "add", str(path))
    git(publishing.checkout, "commit", "-m", "Invalid rule")
    result = publishing.run()
    assert result.returncode != 0
    assert "federation_rule_id" in result.stderr
