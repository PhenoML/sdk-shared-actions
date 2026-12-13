const {execFileSync} = require('node:child_process');
const {appendFileSync, readFileSync} = require('node:fs');
const {createRequire} = require('node:module');
const {posix, resolve} = require('node:path');

function checkPaths(number) {
  const {GITHUB_OUTPUT, GITHUB_REPOSITORY, INTERNAL_PATHS} = process.env;
  const patterns = (INTERNAL_PATHS ?? '').split('\n').map(line => line.trim()).filter(Boolean);
  if (!patterns.length) throw new Error('Specify internal-paths.');
  const paths = execFileSync('gh', [
    'api', '--paginate',
    `repos/${GITHUB_REPOSITORY}/pulls/${number}/files?per_page=100`,
    '--jq', '.[] | (.filename, (.previous_filename // empty)) | @json',
  ], {encoding: 'utf8'}).trimEnd().split('\n').map(line => JSON.parse(line));
  const internal = paths.every(path => patterns.some(pattern => posix.matchesGlob(path, pattern)));
  appendFileSync(GITHUB_OUTPUT, `internal=${internal}\n`);
}

async function main() {
  const {GITHUB_EVENT_PATH, GITHUB_REPOSITORY, RELEASE_PLEASE_DIRECTORY} = process.env;
  const {pull_request: pr} = JSON.parse(readFileSync(GITHUB_EVENT_PATH, 'utf8'));
  if (!pr) throw new Error('Run on a pull request.');
  if (process.argv[2] === '--paths') {
    checkPaths(pr.number);
    return;
  }

  const requireConsumer = createRequire(resolve(RELEASE_PLEASE_DIRECTORY, 'package.json'));
  const {Manifest} = requireConsumer('release-please');
  const {parseConventionalCommits} = requireConsumer('release-please/build/src/commit');
  const [owner, repo] = GITHUB_REPOSITORY.split('/');
  const manifest = await Manifest.fromManifest({
    repository: {owner, repo},
    getFileJson: async file => JSON.parse(readFileSync(file, 'utf8')),
  }, pr.base.ref);
  const {'.': strategy} = await manifest.getStrategiesByPath();
  if (!strategy) throw new Error('The Release Please config must define a root package.');

  // Only the release decision matters here. Skip building file updates.
  strategy.buildUpdates = async () => [];
  strategy.extraFileUpdates = async () => [];
  const commits = parseConventionalCommits([{
    sha: '',
    message: `${pr.title} (#${pr.number})`,
    pullRequest: {body: pr.body ?? ''},
  }]);
  const release = await strategy.buildReleasePullRequest(commits);
  if (release) {
    console.log('::error::Only internal SDK files changed. Use a non-releasing PR title such as ci: or chore:.');
    process.exitCode = 1;
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
