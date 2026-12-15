# import-dispatched-openapi-spec

Run this composite action before SDK generation in a workflow that handles
`repository_dispatch` events of type `spec-updated`. For manual runs, the
action skips import and generation uses the committed `api/openapi.yaml`.

Send only the public OpenAPI contract in `client_payload`. Set `spec_b64` to
the base64-encoded document, or to the base64-encoded gzip bytes when using
compression. Set `spec_encoding` to `base64` (the default) or `gzip+base64`.
Set `spec_sha` to the lowercase SHA-256 digest of the original document. The
action verifies the digest before writing `api/openapi.yaml`.

See [`action.yml`](action.yml) for the action definition.
