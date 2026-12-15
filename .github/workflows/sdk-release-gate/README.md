# sdk-release-gate

Call this reusable workflow before publishing an SDK. It reads the SDK version
and Fern's `originGitCommit`, checks the version tag, and validates the
`backend-origin/<originGitCommit>` tag name. It verifies the bundled OpenAPI
spec when the version is ready to publish.

| Release state | Caller action |
| --- | --- |
| `publish` | Publish the package in the SDK repository, then finalize after publishing succeeds. |
| `repair` | Run finalization to repair metadata for the version already tagged at this commit. |
| `skip` | Skip publishing and finalization because the version tag points to another commit. |

Use `should_publish` and `should_finalize` to control the caller's jobs. Pass
`version_tag`, `origin_commit`, and `origin_tag` to
[`sdk-release-finalize`](../sdk-release-finalize/README.md).

Grant the job `contents: read`. See the
[workflow definition](../sdk-release-gate.yml) for
inputs and outputs.
