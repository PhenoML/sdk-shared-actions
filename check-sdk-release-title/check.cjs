const {execFileSync} = require('node:child_process');
const {readFileSync} = require('node:fs');
const {buildStrategy} = require('release-please/build/src/factory');
const {parseConventionalCommits} = require('release-please/build/src/commit');

async function main() {
  const {GITHUB_EVENT_PATH, GITHUB_REPOSITORY, RELEASE_TYPE} = process.env;
  const {pull_request: pr} = JSON.parse(readFileSync(GITHUB_EVENT_PATH, 'utf8'));
  if (!pr || !['go', 'python'].includes(RELEASE_TYPE)) {
    throw new Error('Run on a pull request and set release-type to go or python to match the SDK release configuration.');
  }
  const [owner, repo] = GITHUB_REPOSITORY.split('/');
  const strategy = await buildStrategy({
    github: {repository: {owner, repo}},
    targetBranch: pr.base.ref,
    releaseType: RELEASE_TYPE,
  });

  // Only the release decision matters here. Skip building file updates.
  strategy.buildUpdates = async () => [];
  const commits = parseConventionalCommits([{
    sha: '',
    message: `${pr.title} (#${pr.number})`,
    pullRequest: {body: pr.body ?? ''},
  }]);
  const release = await strategy.buildReleasePullRequest(commits);
  if (!release) return;

  const paths = execFileSync('gh', [
    'api', '--paginate',
    `repos/${GITHUB_REPOSITORY}/pulls/${pr.number}/files?per_page=100`,
    '--jq', '.[] | (.filename, (.previous_filename // empty)) | @json',
  ], {encoding: 'utf8'}).trimEnd().split('\n').map(line => JSON.parse(line));
  const internalPathsOnly = paths.every(path =>
    /^(?:\.github|tools|tests|examples)\//.test(path) ||
    path.endsWith('.md') ||
    path === 'api/openapi.yaml' ||
    path === 'Makefile'
  );
  if (internalPathsOnly) {
    console.log('::error::Only internal SDK files changed. Use a non-releasing PR title such as ci: or chore:.');
    process.exitCode = 1;
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
