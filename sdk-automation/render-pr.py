"""Render PR metadata for the staged regeneration diff."""

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

from policy import SPEC_PATH, config, git_paths

TITLE = re.compile(r"(?:feat!?|fix|chore): (?!\s)[^@#]+")


def single_line(value: object, limit: int) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= limit
        and value == value.strip()
        and value.isprintable()
    )


def read_metadata() -> tuple[str, str, list[str], str] | None:
    try:
        metadata = json.loads(os.environ.get("PR_METADATA", ""))
    except (ValueError, RecursionError):
        return None
    if not isinstance(metadata, dict):
        return None
    title = metadata.get("title")
    summary = metadata.get("summary")
    changelog = metadata.get("changelog")
    migration = metadata.get("migration")
    if not (
        single_line(title, 72)
        and TITLE.fullmatch(title)
        and single_line(summary, 600)
        and isinstance(changelog, list)
        and 1 <= len(changelog) <= 5
        and all(single_line(entry, 400) for entry in changelog)
    ):
        return None
    if title.startswith("feat!:"):
        if not single_line(migration, 600):
            return None
    elif migration != "":
        return None
    return title, summary, changelog, migration


def markdown(text: str) -> str:
    # Keep inline code while neutralizing HTML, Markdown links, and GitHub references.
    return re.sub(
        r"`[^`]+`|[&<>@#\[\]]",
        lambda match: match[0] if match[0].startswith("`") else f"&#{ord(match[0])};",
        text,
    )


def render(directory: Path) -> None:
    upstream_title = os.environ.get("UPSTREAM_PR_TITLE", "")
    if not single_line(upstream_title, 256):
        upstream_title = ""

    settings = config()
    sdk = settings["name"]
    maintenance = os.environ["MODE"] == "maintenance"
    if os.environ["CLASSIFY"] != "false":
        metadata = read_metadata()
    elif maintenance:
        metadata = (
            "chore: refresh SDK generator tooling",
            f"Update the {sdk} generator tooling without changing the generated client.",
            ["Refresh generator dependencies."],
            "",
        )
    elif git_paths(
        "diff", "--cached", "--name-only", "-z", "--no-renames", "--", SPEC_PATH
    ):
        metadata = (
            "chore: sync the upstream OpenAPI contract",
            f"Update the OpenAPI contract without changing the {sdk} SDK implementation.",
            [upstream_title or "Refresh the bundled OpenAPI specification."],
            "",
        )
    else:
        metadata = (
            "chore: update internal SDK files",
            f"Publish internal changes from the validated {sdk} SDK regeneration.",
            ["Refresh internal SDK files."],
            "",
        )
    if metadata is None:
        print(
            "::warning::PR metadata unavailable or invalid. Review the release classification."
        )
        upstream_subject = re.sub(r"^[\w-]+(?:\([^)]*\))?!?:\s+", "", upstream_title)
        subject = textwrap.shorten(upstream_subject, width=65, placeholder="...")
        title = f"chore: {subject}"
        if subject == "..." or not TITLE.fullmatch(title):
            title = f"chore: review {sdk} SDK regeneration"
        summary = f"Review the regenerated {sdk} SDK and its release classification."
        stat = subprocess.check_output(
            ["git", "diff", "--cached", "--stat"], text=True
        ).rstrip()
        changelog = (
            f"Latest upstream change: {markdown(upstream_title)}.\n\n"
            if upstream_title
            else ""
        )
        changelog += textwrap.indent(stat, "    ")
        migration = ""
        (directory / "draft").touch()
    else:
        title, summary, entries, migration = metadata
        changelog = "\n".join(f"- {markdown(entry)}" for entry in entries)

    spec = os.environ.get("SPEC_SHA", "")
    upstream_sha = os.environ.get("PHENOSTORE_SHA", "")
    provenance = []
    if re.fullmatch(r"[a-fA-F0-9]{40}", upstream_sha):
        url = f"{settings['upstream']}/commit/{upstream_sha}"
        provenance.append(f"- Upstream commit [`{upstream_sha[:12]}`]({url})")
    if re.fullmatch(r"[a-fA-F0-9]{7,64}", spec):
        provenance.append(f"- OpenAPI spec identifier `{spec}`")
    if not provenance:
        provenance.append(
            "- Generator maintenance using the committed OpenAPI spec."
            if maintenance
            else "- Regenerated from the committed OpenAPI spec."
        )

    sections = [f"## Summary\n\n{markdown(summary)}", f"## Changelog\n\n{changelog}"]
    if migration:
        sections.append(f"## Migration\n\n{markdown(migration)}")
    sections.append("## Source\n\n" + "\n".join(provenance))
    validation = "SDK validation passed before publication."
    sections.append(
        f"## Testing\n\n- [x] {validation}\n"
        "- [ ] Approve pending CI workflows or dispatch CI on this branch."
    )
    review = (
        "Use the reviewed Conventional Commit PR title as the squash commit subject."
    )
    if metadata is None:
        review = f"Automatic release classification was unavailable. {review}"
    sections.append(f"## Before merging\n\n- [ ] {review}")
    (directory / "title").write_text(title + "\n", encoding="utf-8")
    (directory / "body.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")


if __name__ == "__main__":
    render(Path(sys.argv[1]))
