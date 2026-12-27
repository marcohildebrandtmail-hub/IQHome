"""A new version reaches people only after all checks, and nobody else can change what runs."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
FOLDER = ROOT / ".github" / "workflows"
FILES = {path.name: yaml.safe_load(path.read_text("utf-8")) for path in FOLDER.glob("*.yml")}


def test_a_release_waits_for_the_checks():
    jobs = FILES["release.yml"]["jobs"]
    assert jobs["validate"]["uses"] == "./.github/workflows/validate.yml"
    assert jobs["release"]["needs"] == "validate"
    # A condition like always() would run it after a failed check, too.
    assert jobs["release"]["if"] == "github.ref == 'refs/heads/main'"
    checks = FILES["validate.yml"]["jobs"]
    assert {"code", "unit", "hassfest"} <= set(checks)
    assert not [name for name, job in checks.items() if "continue-on-error" in str(job)]


def test_only_the_release_may_write():
    for name, content in FILES.items():
        assert content["permissions"] == {"contents": "read"}, name
        writing = [key for key, job in content["jobs"].items() if "permissions" in job]
        assert writing == (["release"] if name == "release.yml" else [])


def test_foreign_steps_are_pinned():
    for name, content in FILES.items():
        for job in content["jobs"].values():
            for step in job.get("steps", ()):
                if "uses" in step:
                    assert re.search(r"@[0-9a-f]{40}$", step["uses"]), f"{name}: {step['uses']}"


def test_the_oldest_allowed_home_assistant_is_tested():
    versions = [
        item["ha"]
        for item in FILES["validate.yml"]["jobs"]["unit"]["strategy"]["matrix"]["include"]
    ]
    assert versions == [json.loads((ROOT / "hacs.json").read_text())["homeassistant"], "newest"]
