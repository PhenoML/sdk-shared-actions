# sdk-release-finalize

Call this reusable workflow after publishing the SDK package succeeds, or when
[`sdk-release-gate`](../sdk-release-gate/README.md) reports `repair`. It ensures
the SDK version tag exists. By default it also ensures the GitHub release and
Fern origin tag exist, and preserves the generation commit as a
`fern-generation/<commit>` tag when a Fern replay lock is present.

Pass the gate's `version_tag`, `origin_commit`, and `origin_tag` outputs as
`version-tag`, `origin-commit`, and `origin-tag`. The workflow defaults to
tagging the caller's checked-out commit.

Grant the job `contents: write`. See the
[workflow definition](../sdk-release-finalize.yml) for
inputs and outputs.
