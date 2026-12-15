# publish-sdk-regeneration

Run this composite action after SDK generation and validation. It stages the
paths allowed by the [SDK automation policy](../sdk-automation/README.md) and
publishes the changes to a pull request targeting `main`.

- `mode: regeneration` (default) uses the `sdk/regenerate` branch. Set
  `adapted: 'true'` if handwritten changes from
  [`adapt-generated-sdk`](../adapt-generated-sdk/README.md) passed SDK validation.
- `mode: maintenance` publishes generator and generated changes to a per-run
  `maintenance/generator-*` branch. Use
  [`find-generator-pr`](../find-generator-pr/README.md) before starting the
  upgrade to avoid duplicates.

When staged paths may affect consumers, the action uses the committed
`.github/prompts/generate-pr-metadata.md` to draft PR metadata from the staged
diff. PR descriptions for dispatch-triggered regeneration include the contract
digest. The action checks that the staged tree still matches before publishing.

Grant the job `id-token: write` for OIDC and `contents: write` and
`pull-requests: write` to publish. See [`action.yml`](action.yml) for the inputs.
