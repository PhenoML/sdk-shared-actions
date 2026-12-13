#!/usr/bin/env bash
set -euo pipefail

# Use the production dependency lock for the exact action the SDK will run.
action=$(ruby -ryaml -e '
  workflow = YAML.safe_load(File.read(ARGV.fetch(0)), aliases: true)
  actions = workflow.fetch("jobs").values.flat_map { |job| job.fetch("steps", []) }
    .map { |step| step["uses"] }.compact
    .grep(%r{\A(?:googleapis|release-please-oss)/release-please-action@[\w./-]+\z}).uniq
  abort "Expected one Release Please action reference in #{ARGV[0]}" unless actions.size == 1
  puts actions.first
' "$RELEASE_WORKFLOW")
directory=$(mktemp -d "$RUNNER_TEMP/release-please.XXXXXXXX")
url="https://raw.githubusercontent.com/${action%@*}/${action#*@}"
for file in package.json package-lock.json; do
  curl --fail --silent --show-error --location "$url/$file" --output "$directory/$file"
done
npm ci --prefix "$directory" --omit=dev --ignore-scripts --no-audit --no-fund
echo "directory=$directory" >> "$GITHUB_OUTPUT"
