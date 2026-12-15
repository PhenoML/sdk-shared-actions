"""Read the SDK policy from the checked-out commit and apply its path rules."""

import json
import os
import re
import subprocess
from fnmatch import fnmatchcase

CONFIG_PATH = ".github/sdk-automation.json"
SPEC_PATH = "api/openapi.yaml"


def config():
    try:
        sdk = json.loads(
            subprocess.check_output(["git", "show", f"HEAD:{CONFIG_PATH}"])
        )
        validate(sdk)
    except (subprocess.CalledProcessError, TypeError, ValueError) as error:
        raise SystemExit(f"Invalid SDK policy in {CONFIG_PATH}: {error}") from None
    return sdk


def validate(sdk):
    def fields(value, required, optional, key):
        if not isinstance(value, dict):
            raise TypeError(f"{key} must be an object")
        if missing := required - value.keys():
            raise ValueError(f"{key} is missing {', '.join(sorted(missing))}")
        if unexpected := value.keys() - required - optional:
            raise ValueError(
                f"{key} has unknown fields: {', '.join(sorted(unexpected))}"
            )

    def strings(value, key):
        if not isinstance(value, list) or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise ValueError(f"{key} must be an array of nonempty strings")

    fields(
        sdk,
        {
            "name",
            "federation_rule_id",
            "generated",
            "maintenance",
            "adaptation",
            "release",
        },
        {"regeneration"},
        "policy",
    )
    if not isinstance(sdk["name"], str) or not sdk["name"].strip():
        raise ValueError("name must be a nonempty string")
    rule = sdk["federation_rule_id"]
    if not isinstance(rule, str) or not re.fullmatch(r"fdrl_[a-zA-Z0-9]+", rule):
        raise ValueError("federation_rule_id must be an Anthropic federation rule ID")
    for key in ("generated", "maintenance", "regeneration"):
        strings(sdk.get(key, []), key)
    for key in ("adaptation", "release"):
        required = {"include", "tools"} if key == "adaptation" else {"include"}
        fields(sdk[key], required, {"exclude"}, key)
        for field, value in sdk[key].items():
            strings(value, f"{key}.{field}")
    if any(
        not re.fullmatch(r"[a-zA-Z0-9_-]+", tool) for tool in sdk["adaptation"]["tools"]
    ):
        raise ValueError("adaptation.tools must contain only command names")


def git_paths(*args):
    return os.fsdecode(subprocess.check_output(["git", *args])).split("\0")[:-1]


def matches(path, patterns):
    return any(fnmatchcase(path, pattern) for pattern in patterns)


def allowed(path, rules):
    return matches(path, rules["include"]) and not matches(
        path, rules.get("exclude", [])
    )


def can_adapt(path, sdk):
    return allowed(path, sdk["adaptation"]) and not matches(path, sdk["generated"])
