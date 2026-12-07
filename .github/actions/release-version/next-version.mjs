// The version semantic-release would cut in a clone, on stdout; its log goes
// to stderr. Nothing on stdout when there is nothing to release.
//
// Usage: node next-version.mjs <clone> <its remote's URL>
//
// A dry run through semantic-release's API with the repository's own
// branches and commit-analyzer settings and no other plugin: the others
// (github, git, exec) check credentials or act, and none of them has a say
// in the version.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import semanticRelease from "../../../tools/semantic-release/node_modules/semantic-release/index.js";

const ANALYZER = "@semantic-release/commit-analyzer";
const [cwd, repositoryUrl] = process.argv.slice(2);
const config = JSON.parse(readFileSync(join(cwd, ".releaserc.json"), "utf8"));
const analyzer = (config.plugins ?? []).find((p) => (Array.isArray(p) ? p[0] : p) === ANALYZER) ?? ANALYZER;

const result = await semanticRelease(
  { ...config, repositoryUrl, plugins: [analyzer], dryRun: true, ci: false },
  { cwd, env: process.env, stdout: process.stderr, stderr: process.stderr },
);
if (result) console.log(result.nextRelease.version);
