# check-sdk-release-title

Run this composite action in pull request CI with the PR's base commit checked
out. It uses the base commit's [SDK automation policy](../sdk-automation/README.md)
to evaluate changed paths, including both sides of renames.

If no changed path matches the release rules, the title must use `ci:` or
`chore:`, with an optional scope. Breaking-change markers and release overrides
are disallowed on these PRs.

Grant the job `contents: read` for checkout and `pull-requests: read` for the
list of changed paths. See [`action.yml`](action.yml) for the action definition.
