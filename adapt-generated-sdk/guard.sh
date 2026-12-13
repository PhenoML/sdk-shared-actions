#!/usr/bin/env bash
# Compare the complete working tree before and after adaptation, including new files.
set -euo pipefail
git add -A -- .
tree=$(git write-tree)
git reset --quiet HEAD -- .
if [[ "$1" == snapshot ]]; then
  echo "tree=$tree" >> "$GITHUB_OUTPUT"
  exit 0
fi

# Generator output is immutable, except for the Go wrapper's handwritten aliases.
allowed=(':(exclude)phenostore/' ':(exclude)examples/' ':(exclude)README.md')
generated=(phenostore/gen/)
case "$SDK" in
  python) allowed+=(':(exclude)tests/') ;;
  go) generated+=(':(exclude)phenostore/gen/types.go') ;;
  *) exit 1 ;;
esac
git diff --exit-code --name-only "$BEFORE" "$tree" -- . "${allowed[@]}"
git diff --exit-code --name-only "$BEFORE" "$tree" -- "${generated[@]}"
