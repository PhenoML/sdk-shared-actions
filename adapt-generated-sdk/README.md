# adapt-generated-sdk

Run this composite action after SDK regeneration fails a handwritten compatibility
check. It uses Claude and the SDK repository's
`.github/prompts/adapt-to-generated-changes.md` to adapt handwritten files.
The action checks the changes against the [SDK automation policy](../sdk-automation/README.md),
which protects generated files and limits where the adapter can edit.

Grant the job `id-token: write` for OIDC and rerun the SDK's validation after
adaptation. Pass `adapted: 'true'` to
[`publish-sdk-regeneration`](../publish-sdk-regeneration/README.md) after validation passes.

See [`action.yml`](action.yml) for the action definition.
