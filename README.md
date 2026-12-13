# sdk-shared-actions

Shared GitHub Actions and reusable workflows for the Phenoml SDK repos.

## Actions

- [`bundle-openapi-spec`](bundle-openapi-spec/README.md) — fetches the
  combined OpenAPI spec for an SDK's source commit and writes it to the
  working tree.
- [`extract-code-examples`](extract-code-examples/README.md) — parses a
  Fern-generated SDK and writes a `code-examples.json` manifest mapping
  HTTP method + path to SDK call source, request body, and response body.
- [`commit-artifacts`](commit-artifacts/README.md) — stages, commits, and
  pushes the given files back to the PR branch (rebasing + retrying on
  concurrent pushes). The shared "write it back" step for the generator
  actions above, which only produce files.
- [`verify-openapi-spec`](verify-openapi-spec/README.md) — fails an SDK's
  publish job if the bundled spec is missing or stale.

## Reusable workflows

- [`sdk-release-gate`](.github/workflows/sdk-release-gate.yml) — runs the
  shared pre-publish release gate for generated SDKs: extract the SDK version,
  report whether the release should publish, repair metadata, or skip, read
  Fern's `originGitCommit`, verify the bundled OpenAPI spec for new publishes,
  and validate the prefixed `backend-origin/<originGitCommit>` release tag
  name. Version tags, origin release tags, GitHub releases, package builds,
  and registry publish jobs stay in each SDK repo.
- [`sdk-release-finalize`](.github/workflows/sdk-release-finalize.yml) —
  reconciles release metadata after an SDK package publish succeeds: it ensures
  the normal SDK version tag/release, the Fern origin release tag, and, when
  Fern Replay is configured, the stable replay generation tag all exist and
  point at the expected commits.
- [`sync-fern-artifacts`](.github/workflows/sync-fern-artifacts.yml) — runs
  bundle → extract → commit in a single ordered run, so the bundled spec and
  its derived `code-examples.json` are always generated together and land in
  one commit. SDK repos call this instead of separate bundle/extract
  workflows, which could race (extract reading a stale spec) and never
  self-heal. See the workflow header for inputs.

## Phenostore SDK automation

The Go and Python clients use these composite actions on Ubuntu with Git,
Python 3.11+, and the GitHub CLI. Keep the caller on a clean checkout of
`main`. Each SDK owns its generator, wrapper instructions, validation commands
and Release Please workflow.

- `import-dispatched-openapi-spec` decodes a `spec-updated` dispatch. Manual
  runs use the committed spec and skip this step.
- `adapt-generated-sdk` runs after a compatibility failure. It reads the
  caller's `.github/prompts/adapt-to-generated-changes.md` and rejects edits
  outside the handwritten files. Run the SDK checks again before publishing.
- `find-generator-pr` returns an open maintenance branch as `branch`. Skip
  the upgrade and publication when this output is nonempty.
- `publish-sdk-regeneration` accepts `mode: regeneration` (default) or
  `maintenance`. Set `adapted: 'true'` only after validating wrapper changes.
  The action selects the SDK files and compares their staged Git tree before
  and after generating metadata. Regeneration updates `sdk/regenerate`.
  Maintenance creates an isolated branch for each run.
- `check-sdk-release-title` uses `pull-requests: read` on PR events, including
  edits. Check out the PR's base commit with `contents: read` so the action
  can read the SDK's root-package Release Please config and manifest. Supply
  `internal-paths` as newline-separated globs, such as `tests/**` or
  `**/*_test.go`. The action flags a releasable squash message only when
  every changed path, including both sides of renames, matches those globs.
  The action loads Release Please only after all paths match. It uses the
  consumer checkout's installation by default.
  Set `release-please-directory` if the installation is elsewhere. If the
  SDK releases with `release-please-action`, set `release-please-workflow`
  to that workflow's path. The check installs from the action ref's npm
  lockfile.

Adaptation and publication take `sdk` (`go` or `python`) and `federation-rule`
(the caller's Anthropic rule ID). The caller grants `id-token: write` for
Claude and `contents: write` and `pull-requests: write` for publishing.
Authorize the generation and maintenance workflows and their event types
in the federation rules. No prompt runs for empty, spec-only or tooling-only
diffs during publication. Changes to SDK code or Go module requirements get
a structured classification. Invalid metadata opens a draft with a provisional
`chore:` title and preserves review status on existing PRs.

With Node.js 24 and pytest installed, run `python -m pytest tests`. Set
`RELEASE_PLEASE_DIRECTORY` to the directory containing your Release Please
installation if it is outside the repository root. CI uses the dependency
lock from this repository's release workflow.
