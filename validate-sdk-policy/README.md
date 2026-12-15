# validate-sdk-policy

Run this composite action in SDK CI with the proposed commit checked out. It
validates the [SDK automation policy](../sdk-automation/README.md) against
examples from the SDK repository's `.github/sdk-automation-tests.json`.

Use a nonempty JSON object keyed by representative repository-relative paths.
Give each path the expected boolean values for `generated`, `adaptable`, and
`release`.

See [`action.yml`](action.yml) for the action definition.
