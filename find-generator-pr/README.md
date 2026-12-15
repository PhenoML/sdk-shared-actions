# find-generator-pr

Run this composite action before starting a generator upgrade. It looks for an
open pull request targeting `main` from a same-repository
`maintenance/generator-*` branch. Skip the upgrade when the `branch` output is
nonempty.

Grant the job `pull-requests: read` and make the GitHub CLI available.
See [`action.yml`](action.yml) for the output definition.
