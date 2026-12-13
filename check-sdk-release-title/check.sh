#!/usr/bin/env bash
set -euo pipefail
# Release Please reads the squash subject. Check both sides of renames.
release='^(feat|fix|deps)(\([^)]*\))?!?:'
if [[ "$PR_TITLE" =~ $release || "$PR_TITLE" =~ ^[^:]+!: ]]; then
  paths=$(gh api --paginate "repos/$GITHUB_REPOSITORY/pulls/$PR_NUMBER/files?per_page=100" \
    --jq '.[] | .filename, (.previous_filename // empty)')
  while IFS= read -r path; do
    case "$path" in
      .github/*|api/openapi.yaml|tools/*|tests/*|examples/*|*.md|Makefile) ;;
      *) exit 0 ;;
    esac
  done <<< "$paths"
  echo "::error::Only internal SDK files changed. Use a non-releasing PR title such as ci: or chore:."
  exit 1
fi
