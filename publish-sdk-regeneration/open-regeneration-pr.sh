#!/usr/bin/env bash
# Publish validated spec/client changes from a clean checkout of main.
set -euo pipefail

# Rebuild the index from the explicit allowlist, preserving working-tree edits.
git reset --quiet HEAD -- .
case "$SDK:$MODE" in
  python:maintenance) git add -- tools/pyproject.toml tools/uv.lock phenostore/gen/ ;;
  go:maintenance) git add -- tools/go.mod tools/go.sum go.mod go.sum phenostore/gen/generated.go ;;
  python:regeneration|go:regeneration) git add -- api/openapi.yaml phenostore/gen/ ;;
  *) echo "Unknown SDK or publication mode" >&2; exit 1 ;;
esac
if [[ "${INCLUDE_WRAPPER_CHANGES:-false}" == true ]]; then
  git add -- phenostore/ examples/ README.md
  if [[ "$SDK" == python ]]; then git add -- tests/; fi
fi

# A contract-only sync or tools-only upgrade cannot be a new SDK feature.
export CLASSIFY=false
if ! git diff --cached --quiet -- phenostore/ go.mod; then
  CLASSIFY=true
fi
tree=$(git write-tree)
if [[ -n "${VALIDATED_TREE:-}" && "$tree" != "$VALIDATED_TREE" ]]; then
  echo "SDK changes differ from the validated diff; refusing to publish." >&2
  exit 1
fi

changed=true
if git diff --cached --quiet; then
  changed=false
fi
if [[ "${1:-}" == "--check" ]]; then
  printf 'classify=%s\ntree=%s\nchanged=%s\n' "$CLASSIFY" "$tree" "$changed" >> "${GITHUB_OUTPUT:?}"
  if [[ "$changed" == false ]]; then
    echo "SDK and spec already match main."
  fi
  exit 0
fi

: "${GH_REPO:?GH_REPO must identify the SDK repository}"
if [[ "$MODE" == maintenance ]]; then
  if [[ "$changed" == false ]]; then
    echo "Generator and client already match main."
    exit 0
  fi
  branch="maintenance/generator-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
else
  branch="sdk/regenerate"
fi

pr_number=$(gh pr list --repo "$GH_REPO" --base main --head "$branch" \
  --state open --json number,isCrossRepository \
  --jq 'map(select(.isCrossRepository == false))[0].number // empty')

if [[ "$changed" == false ]]; then
  echo "SDK and spec already match main."
  # Only an upstream dispatch supplies the spec needed to identify an obsolete PR.
  if [[ -n "$pr_number" && "${GITHUB_EVENT_NAME:-}" == "repository_dispatch" ]]; then
    gh pr close "$pr_number" --repo "$GH_REPO"
  fi
  exit 0
fi

if [[ "$MODE" == regeneration && "${GITHUB_EVENT_NAME:-}" == workflow_dispatch && -n "$pr_number" ]]; then
  echo "::error::Resolve the pending upstream regeneration before replacing it manually."
  exit 1
fi

metadata_dir=$(mktemp -d)
trap 'rm -rf -- "$metadata_dir"' EXIT
python3 "$(dirname "${BASH_SOURCE[0]}")/render-regeneration-pr.py" "$metadata_dir"
title=$(< "$metadata_dir/title")
body_file="$metadata_dir/body.md"

# Maintenance requires a new branch. Regeneration leases the current remote tip
# so a concurrent push cannot be overwritten.
remote_sha=""
if [[ "$MODE" == regeneration ]]; then
  remote_sha=$(git ls-remote origin "refs/heads/$branch" | cut -f1)
fi
git switch -C "$branch"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -m "$title"
git push --force-with-lease="refs/heads/$branch:$remote_sha" \
  origin "HEAD:refs/heads/$branch"

if [[ -n "$pr_number" ]]; then
  gh pr edit "$pr_number" --repo "$GH_REPO" --title "$title" --body-file "$body_file"
else
  create_args=(--repo "$GH_REPO" --base main --head "$branch")
  if [[ -f "$metadata_dir/draft" ]]; then create_args+=(--draft); fi
  gh pr create "${create_args[@]}" --title "$title" --body-file "$body_file"
fi
