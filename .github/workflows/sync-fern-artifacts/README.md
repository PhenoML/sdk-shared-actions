# sync-fern-artifacts

Call this reusable workflow on same-repository Fern pull requests. It bundles
the OpenAPI spec, extracts `code-examples.json` from that spec, and commits
both files together to the PR branch. Running the steps in order gives the
extractor the spec fetched in the same run.

Set the required `spec-path` to the destination for the bundled spec.
`metadata-path` defaults to `.fern/metadata.json`. Grant the job
`contents: write` so it can push the commit.

See the [workflow definition](../sync-fern-artifacts.yml).
