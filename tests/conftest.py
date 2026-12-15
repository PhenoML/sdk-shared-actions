import json
from pathlib import Path

import pytest


@pytest.fixture
def sdk_policy():
    def write(root: Path, sdk: str):
        path = root / ".github/sdk-automation.json"
        path.parent.mkdir(exist_ok=True)
        flat = sdk == "flat"
        config = {
            "name": "Flat" if flat else "Nested",
            "federation_rule_id": "fdrl_Flat" if flat else "fdrl_Nested",
            "generated": [
                "product/generated/client.gen" if flat else "product/generated/*"
            ],
            "maintenance": (
                [
                    "generator/options.cfg",
                    "generator/versions.lock",
                    "runtime.manifest",
                    "runtime.lock",
                ]
                if flat
                else ["generator/options.toml", "generator/tooling.lock"]
            ),
            "adaptation": {
                "include": ["product/*", "samples/*", "README.md"]
                + ([] if flat else ["qa/*"]),
                "tools": ["build-wrapper" if flat else "check-wrapper"],
            },
            "release": {
                "include": (
                    ["product/*", "runtime.manifest", "runtime.lock"]
                    if flat
                    else ["product/*", "package.toml", "package.lock"]
                ),
                "exclude": ["*_test.src"] if flat else [],
            },
        }
        path.write_text(json.dumps(config))
        return path

    return write
