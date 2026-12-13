"""Read the SDK policy from the checked-out commit and apply its path rules."""

import json
import os
import subprocess
from fnmatch import fnmatchcase

CONFIG_PATH = ".github/sdk-automation.json"


def config():
    return json.loads(subprocess.check_output(["git", "show", f"HEAD:{CONFIG_PATH}"]))


def git_paths(*args):
    return os.fsdecode(subprocess.check_output(["git", *args])).split("\0")[:-1]


def matches(path, patterns):
    return any(fnmatchcase(path, pattern) for pattern in patterns)


def allowed(path, rules):
    return matches(path, rules["include"]) and not matches(
        path, rules.get("exclude", [])
    )
