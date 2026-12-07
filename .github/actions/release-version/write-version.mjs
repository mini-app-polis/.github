// Write a version into the version files of the repository in the working
// directory, with the prepareCmd of its .releaserc.json
// (@semantic-release/exec): the command the release itself writes them with,
// so each repository says in one place which files hold its version.
//
// Usage: node write-version.mjs X.Y.Z
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

const fail = (message) => {
  console.error(`::error::${message}`);
  process.exit(1);
};

const version = process.argv[2] ?? "";
if (!/^\d+\.\d+\.\d+$/.test(version)) fail(`'${version}' is not a release version, X.Y.Z.`);

const { plugins = [] } = JSON.parse(readFileSync(".releaserc.json", "utf8"));
const commands = plugins
  .filter((p) => Array.isArray(p) && p[0] === "@semantic-release/exec" && p[1]?.prepareCmd)
  .map((p) => p[1].prepareCmd);
if (commands.length === 0) {
  fail("No @semantic-release/exec prepareCmd in .releaserc.json, so nothing says which files hold the version.");
}

for (const template of commands) {
  const command = template.replaceAll("${nextRelease.version}", version);
  // semantic-release fills in every ${...}; only the version is known here.
  if (command.includes("${")) fail(`prepareCmd uses more than \${nextRelease.version}: ${template}`);
  execFileSync("bash", ["-c", command], { stdio: ["ignore", "inherit", "inherit"] });
}
console.log(`Wrote ${version} into the version files.`);
