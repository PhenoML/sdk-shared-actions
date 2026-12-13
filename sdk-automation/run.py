"""Apply the checked-out SDK policy for one of the shared actions."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from policy import SPEC_PATH, allowed, can_adapt, config, git_paths, matches


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print(f"{name}={value}", file=stream)


def stage(sdk):
    mode = os.environ["MODE"]
    patterns = sdk["generated"] + sdk.get(mode, [])
    if mode == "regeneration":
        patterns.append(SPEC_PATH)
    adapted = (
        mode == "regeneration" and os.environ.get("INCLUDE_WRAPPER_CHANGES") == "true"
    )
    paths = {
        path
        for path in git_paths(
            "ls-files", "-z", "--modified", "--others", "--exclude-standard"
        )
        if matches(path, patterns) or (adapted and can_adapt(path, sdk))
    }
    if paths:
        subprocess.run(
            [
                "git",
                "--literal-pathspecs",
                "add",
                "-A",
                "--pathspec-from-file=-",
                "--pathspec-file-nul",
            ],
            input=b"".join(os.fsencode(path) + b"\0" for path in sorted(paths)),
            check=True,
        )
    changed = git_paths("diff", "--cached", "--name-only", "-z", "--no-renames")
    print("true" if any(allowed(path, sdk["release"]) for path in changed) else "false")


def verify_adaptation(sdk, tree):
    paths = git_paths(
        "diff", "--name-only", "-z", "--no-renames", os.environ["BEFORE"], tree
    )
    for path in paths:
        if not can_adapt(path, sdk):
            raise SystemExit(f"Adaptation changed a protected path: {path}")


def check_title(sdk):
    pr = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["pull_request"]
    paths = subprocess.check_output(
        [
            "gh",
            "api",
            "--paginate",
            f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{pr['number']}/files?per_page=100",
            "--jq",
            ".[] | (.filename, (.previous_filename // empty)) | @json",
        ],
        text=True,
    )
    if any(allowed(json.loads(path), sdk["release"]) for path in paths.splitlines()):
        return

    body = pr.get("body") or ""
    if not re.fullmatch(r"(?:ci|chore)(?:\([^()\r\n]+\))?: [^\s].*", pr["title"]) or (
        "BEGIN_COMMIT_OVERRIDE" in body
        or re.search(
            r"^\s*(?:BREAKING[ -]CHANGE|RELEASE-AS)\s*:",
            body,
            re.IGNORECASE | re.MULTILINE,
        )
    ):
        print(
            "::error::Internal-only SDK changes require a ci: or chore: title without breaking changes or release overrides."
        )
        raise SystemExit(1)


def verify_examples(sdk):
    examples = json.loads(Path(".github/sdk-automation-tests.json").read_bytes())
    if not isinstance(examples, dict) or not examples:
        raise SystemExit("SDK policy examples must be a nonempty object keyed by path.")
    for path, expected in examples.items():
        actual = {
            "generated": matches(path, sdk["generated"]),
            "adaptable": can_adapt(path, sdk),
            "release": allowed(path, sdk["release"]),
        }
        if expected != actual or any(
            type(value) is not bool for value in expected.values()
        ):
            raise SystemExit(
                f"SDK policy for {path}: expected {expected}, got {actual}"
            )
    print(f"SDK policy passed {len(examples)} path examples.")


sdk = config()
command = sys.argv[1]
if command == "stage":
    stage(sdk)
elif command == "claude-config":
    oidc = json.loads(Path(__file__).with_name("oidc.json").read_text())
    for key in ("organization_id", "workspace_id", "service_account_id"):
        output(key, oidc[key])
    output("federation_rule_id", sdk["federation_rule_id"])
    tools = sdk["adaptation"]["tools"]
    output("tools", "".join(f",Bash({tool}:*)" for tool in tools))
elif command == "verify-adaptation":
    verify_adaptation(sdk, sys.argv[2])
elif command == "check-title":
    check_title(sdk)
elif command == "verify-policy":
    verify_examples(sdk)
else:
    raise SystemExit(f"Unknown SDK automation command: {command}")
