# SDK automation policy

Start regeneration and maintenance from a clean checkout of `main`.
Each SDK repository owns its generation and validation commands. The shared
actions use Git, Python 3.11+, and the GitHub CLI.

Commit `.github/sdk-automation.json` to the SDK repository. Actions read the
policy from the checked-out commit.

| Setting | Purpose |
| --- | --- |
| `name` | SDK display name for generated PRs |
| `federation_rule_id` | Anthropic federation rule for this SDK repository |
| `generated` | Generated paths included in regeneration and maintenance and protected during adaptation |
| `regeneration` (optional), `maintenance` | Additional paths to publish in each mode |
| `adaptation.include`, `adaptation.exclude` (optional) | Handwritten paths the adapter can edit and the publisher can include |
| `adaptation.tools` | SDK-specific command names Claude can run during adaptation |
| `release.include`, `release.exclude` (optional) | Paths that may affect consumers, used by the publisher and the title check |

Patterns match case-sensitive, repository-relative paths. Wildcards can match
across directory separators. Exclusions take precedence over inclusions. The
actions validate the policy before applying its rules. Regeneration always
includes `api/openapi.yaml`.

Adaptation and publication use short-lived OIDC credentials for Claude. The
shared organization, workspace, and service account identifiers are in
[`oidc.json`](oidc.json). Each SDK supplies its own federation rule in its policy.
