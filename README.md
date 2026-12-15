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

## SDK regeneration and maintenance

Run the regeneration and maintenance actions from a clean checkout of `main`.
They use Git, Python 3.11+ and the GitHub CLI. Each SDK keeps generation and
validation commands in its own repository.

The actions read `.github/sdk-automation.json` from the checked-out commit.
The file defines these settings:

| Setting | Purpose |
| --- | --- |
| `name` | SDK display name for generated PRs |
| `federation_rule_id` | Anthropic federation rule for this SDK repository |
| `generated` | Generated files included in regeneration and maintenance, and protected during adaptation |
| `regeneration` (optional), `maintenance` | Additional paths to publish in each mode |
| `adaptation.include`, `adaptation.exclude` | Handwritten paths the adapter can edit and the publisher can include |
| `adaptation.tools` | SDK-specific commands Claude can run during adaptation |
| `release.include`, `release.exclude` | Paths that may affect consumers, used by both the publisher and title check |

Patterns match case-sensitive repository-relative paths. A wildcard can
match across directory separators. Exclusions take precedence over
inclusions. The policy is validated before its rules can be applied.
`api/openapi.yaml` is the shared spec destination and is included in
regeneration automatically.

- `import-dispatched-openapi-spec` decodes a `spec-updated` dispatch. The
  importer skips manual runs, which use the committed spec. Send only the
  public contract as `spec_b64`, its `spec_encoding` (`base64` or
  `gzip+base64`) and `spec_sha`, the lowercase
  SHA-256 of the original file. The importer checks the digest before writing.
  PR descriptions use the staged SDK diff and the contract digest.
- `adapt-generated-sdk` reads the SDK's adaptation prompt
  `.github/prompts/adapt-to-generated-changes.md` after a regeneration
  compatibility failure. Re-run SDK validation on the adapted files.
- `find-generator-pr` reports an open generator maintenance branch so the
  caller can skip a duplicate upgrade.
- `publish-sdk-regeneration` reads the SDK's committed
  `.github/prompts/generate-pr-metadata.md` to draft PR metadata when staged
  changes may affect consumers. It compares the staged tree before and after
  drafting. Set `adapted: 'true'` for regeneration after validating the
  wrapper changes. Maintenance publishes generator changes to a per-run
  branch after the SDK checks pass.
- `check-sdk-release-title` reads policy from the PR's base commit. If no
  changed path matches the release rules, the title must use `ci:` or
  `chore:`, with an optional scope. Breaking markers and release overrides
  fail the check. Both sides of a rename are evaluated.
- `validate-sdk-policy` checks the proposed policy in SDK CI. In
  `.github/sdk-automation-tests.json`, map representative paths to the
  expected boolean values for `generated`, `adaptable`, and `release`.

Adaptation and publication use short-lived OIDC credentials for Claude.
The shared organization, workspace and service account identifiers live in
[`sdk-automation/oidc.json`](sdk-automation/oidc.json). Each SDK supplies its
own federation rule in its policy. Grant `id-token: write` to both jobs.
Publication needs `contents: write` and
`pull-requests: write`. The title check needs `contents: read` for the
base checkout and `pull-requests: read` for changed paths.

Run the automation tests with `python -m pytest tests`.
