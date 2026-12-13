#!/usr/bin/env bash
# Compare the complete working tree before and after adaptation, including new files.
set -euo pipefail
git add -A -- .
tree=$(git write-tree)
git reset --quiet HEAD -- .
if [[ "$1" == snapshot ]]; then
  python3 "$(dirname "${BASH_SOURCE[0]}")/../sdk-automation/run.py" adaptation-tools
  echo "tree=$tree" >> "$GITHUB_OUTPUT"
  exit 0
fi

python3 "$(dirname "${BASH_SOURCE[0]}")/../sdk-automation/run.py" verify-adaptation "$tree"
