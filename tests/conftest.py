import json
from pathlib import Path

import pytest


@pytest.fixture
def sdk_policy():
    def write(root: Path, sdk: str):
        path = root / ".github/sdk-automation.json"
        path.parent.mkdir(exist_ok=True)
        go = sdk == "go"
        config = {
            "name": "Go" if go else "Python",
            "upstream": "https://github.com/PhenoML/phenostore",
            "generated": ["phenostore/gen/generated.go" if go else "phenostore/gen/*"],
            "regeneration": ["api/openapi.yaml"],
            "maintenance": (
                ["tools/go.mod", "tools/go.sum", "go.mod", "go.sum"]
                if go
                else ["tools/pyproject.toml", "tools/uv.lock"]
            ),
            "adaptation": {
                "include": ["phenostore/*", "examples/*", "README.md"]
                + ([] if go else ["tests/*"]),
                "tools": ["make", "go" if go else "uv"],
            },
            "release": {
                "include": (
                    ["phenostore/*", "go.mod", "go.sum"]
                    if go
                    else ["phenostore/*", "pyproject.toml", "uv.lock"]
                ),
                "exclude": ["*_test.go"] if go else [],
            },
        }
        path.write_text(json.dumps(config))
        return path

    return write
