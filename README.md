# sdk-shared-actions

Shared GitHub Actions and reusable workflows for the Phenoml SDK repos.

Each composite action has a README alongside its `action.yml`. Each reusable
workflow has a README in a directory named after it under
[`.github/workflows`](.github/workflows/).

From a checkout, list the consumer READMEs with this command.

```sh
git ls-files '*/README.md'
```

Run the automation tests with `python -m pytest tests`.
