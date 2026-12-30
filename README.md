# .github

Org-wide GitHub configuration for **mini-app-polis**. Reusable
workflows, one per stage of a repo's `ci.yml` (ecosystem-standards CD-026).
A repository on the canonical pipeline calls one of them, `pipeline.yml`,
which runs the stages below as its jobs (see The canonical pipeline):

| Stage | Workflow |
|---|---|
| every stage below | `pipeline.yml` — the canonical pipeline, the one workflow a repository's `ci.yml` calls |
| `security` | `security.yml` — the fleet's shared security controls |
| `test` | `python-test.yml` — lock check, lint, format and tests for a uv repo |
| `lint`, `unit`, `integration`, `contract`, `security`, gated by `test` | `stages-test.yml` — the canonical pipeline's stages before `build`, for any profile (see Test stages) |
| `build` | `stages-build.yml` — the commit's one artifact and its SBOM, for any profile (see Build stage) |
| `release` | `release.yml` — semantic-release from the fleet's locked tooling |
| `deploy` | `stages-deploy.yml` — put the build's artifact on the profile's target, unless it already runs that version (see Deploy stage); `lambda-deploy.yml` is its Lambda path, and still callable on its own |
| `verify` | `stages-verify.yml` — ask the target, read-only, whether it runs the release (see Verify stage) |
| `evaluate-pr`, `evaluate-pre`, `evaluate-post` | `stages-evaluate.yml` — a deterministic conformance evaluation of the promote pull request's head commit, which fails its check, of the commit before release, which gates it, and of the published release after `verify`, which reports (see Evaluation stages) |
| `evaluate` | `evaluate.yml` — ask for the repository to be evaluated, without waiting: today's callers, and fleet passes |

Two more sit outside the pipeline: `promote.yml` keeps a `dev` → `main`
pull request open whenever `dev` has something to release, and
`automerge.yml` merges a pull request into `dev` once all its checks pass.
`agent.yml` implements one board task in a repository and opens a pull
request into `dev`, which automerge takes once its checks pass.
`railway-plan.yml` and `railway-apply.yml` plan a repository's Railway
Infrastructure as Code on a pull request and plan again and apply on merge,
as infra does for Terraform.

One is not called by any repository: `required.yml` is the organization
ruleset's required workflow, the security controls a repository on the
pipeline cannot skip (see Enforced and subscribed) and the event deploy
freeze.

Two run from here over the whole fleet and open pull requests into other
repositories' `dev`: `dependency-fix.yml` re-locks packages the dependency
audit flags, and `commons-update.yml` re-locks a consumer onto a new
release of the fleet's own libraries the day it is published.

`evaluate-now.yml` is run by hand from the Actions tab: a fleet pass, one
repository, or an LLM pass, for changes that do not cut a release and for
re-grading everything at once. It calls `evaluate.yml`, so it sends the same
request a release would.

## The canonical pipeline

One pipeline builds, tests, releases, deploys and evaluates every
mini-app-polis repository. A repository subscribes to it with a thin
caller and a profile; it does not copy stages. ecosystem-standards
ADR-0017 records why it runs on GitHub Actions from this repository.

The pipeline's settings that change over time (its current major, the
canary repositories, the soak period and the repositories already moved
onto it) live in `pipeline.yaml` at the root of this repository. Conformance rules read
them from there; nothing else restates them.

### A managed pipeline (v4)

From v4 the pipeline is managed: work reaches `dev` and the owner's part is
approving the promote. Every repository on it gets the whole loop, and the
pipeline's `managed` job fails a run whose repository is missing a secret
the loop needs (`AGENT_APP_CLIENT_ID`, `AGENT_APP_PRIVATE_KEY`,
`REVIEWER_API_KEY`, `REVIEWER_ANTHROPIC_API_KEY`), where v3 skipped that
part silently. The loop:

- **Implement.** The task manager dispatches Ready tasks to the shared agent
  (`agent.yml`), which opens a pull request into `dev` ("Shared agent").
- **Repair.** The agent repairs its own failing change within the task's
  budget before it hands back.
- **Rerun.** The task manager reruns a transient CI failure once, with no
  model call.
- **Fix.** A push to `dev` that fails its stages is fixed in the same run,
  as a pull request into `dev` ("The dev fixer").
- **Review.** A promote is reviewed against the coding standards, and each
  finding is fixed, accepted with a reason or handed back in the review run
  ("The pull request reviewer").

Every fix goes to `dev` through a pull request and automerge's green-checks
gate; nothing commits to `dev` or `main` directly.

A repository moves onto it by pinning `@v4`, the major in `pipeline.yaml`.
One still pinned to `@v3` keeps working, without the `managed` job and
without any later change.

### One commit, one run

A commit's whole build is one workflow run. The pipeline is a single
reusable workflow, `pipeline.yml`, and every stage below is a job of it,
so the run's graph shows every stage of that commit with its result.
Nothing a commit needs runs as a separate workflow chained to it: no
`deployment_status`, `workflow_run` or `repository_dispatch` workflow
carries a stage, and no platform builds or deploys from a branch on its
own.

A repository's caller is its `ci.yml`:

```yaml
name: CI
on:
  push:
    branches: [main, dev]
  pull_request:
permissions:
  contents: read
jobs:
  pipeline:
    permissions:
      contents: write
      issues: write
      pull-requests: write
      id-token: write
      packages: write
      statuses: write
    uses: mini-app-polis/.github/.github/workflows/pipeline.yml@v4 # v<current_major> in pipeline.yaml
    with:
      profile: python-service
      lambda-handler: watcher_cog.handler.lambda_handler
      lambda-architecture: arm64
      lambda-trigger: schedule
      aws-role-arn: ${{ vars.AWS_DEPLOY_ROLE_ARN }}
      aws-region: ${{ vars.AWS_REGION }}
      lambda-function-name: ${{ vars.AWS_FUNCTION_NAME }}
    secrets: inherit
```

That is the caller's whole contract with the pipeline:

- **Inputs.** `pipeline.yml` takes the stage workflows' inputs under the
  same names and with the same defaults, and passes each stage the ones it
  takes, so each stage's section below says what an input means. Where a
  deploy target differs per environment, the plain name is production's and
  a `-development` suffix names development's: `lambda-function-name` and
  `lambda-function-name-development`, `aws-role-arn` and
  `aws-role-arn-development` (empty: `aws-role-arn`), `url` and
  `url-development`, `site-build-env` and `site-build-env-development`. The caller passes repository variables in as inputs
  (`${{ vars.AWS_FUNCTION_NAME }}`); `pipeline.yml` reads no `vars`.
- **Secrets.** `secrets: inherit`, so the repository's and the
  organisation's secrets reach `pipeline.yml`, which passes each stage its
  own: `PROMOTE_APP_CLIENT_ID` and `PROMOTE_APP_PRIVATE_KEY` to `release`
  (it pushes as the promote App), `CI_VALIDATOR_API_KEY` to the evaluation
  stages, `DISCORD_WEBHOOK_URL_ERRORS` to `verify` and `evaluate-pre`,
  `CONTRACT_SUITE_API_KEY` to `contract`, `RAILWAY_TOKEN` and
  `RAILWAY_TOKEN_DEVELOPMENT` to an `api-service` deploy, and
  `CLOUDFLARE_PAGES_API_TOKEN` to an `astro-site` deploy and verify.
- **Permissions.** The `pipeline` job grants the union of what the stages
  ask for, above, whatever the profile: GitHub checks a reusable workflow's
  permissions before any job's `if`. Each job inside `pipeline.yml` is
  granted only its own.
- **Outputs.** For a job of the caller's own that runs after the pipeline
  (`needs: pipeline`): `published` (`true` when the commit has a release),
  `version` (the release's), `deployed` (`true` when the run changed the
  deploy target), and `artifact-name` and `artifact-digest` (the build's
  artifact in the run), such as a job that rebuilds a site's pages after a
  production deploy, or a library's `publish` job.

In the run every job's name starts with `pipeline / `: the gate is
`pipeline / stages / test`, the deploy stage's first job
`pipeline / deploy / plan`.

Branch flow stays outside the run, as today: `promote.yml` keeps a
`dev` → `main` pull request open, `automerge.yml` merges a pull request
into `dev` once its checks pass, and releases to `main` are made by
merging the promotion pull request by hand. `agent.yml` and the fleet
jobs (`commons-update.yml`, `dependency-fix.yml`) are not builds and stay
separate workflows.

### Stage graph

| Stage | Job | Runs on | Needs | Gates |
|---|---|---|---|---|
| Tested on dev | `tested` | push to `main`, except `terraform-infra` | — | the stages (see Testing a tree once) |
| Lint and type check | `lint` | every event but the promote pull request | — | `release`, `deploy` |
| Unit tests | `unit` | the same | — | `release`, `deploy` |
| Integration tests | `integration` | the same | the integration shards, when sharded (see Sharding the integration stage) | `release`, `deploy` |
| Contract tests | `contract` | the same | — | `release`, `deploy` |
| Terraform plan | `plan` | the same | — | `release`, `deploy` |
| Security | `security` | the same | — | `release`, `deploy` |
| Test gate | `test` | the same | `lint`, `unit`, `integration`, `contract`, `plan`, `security` | `release`, `deploy` |
| Record of the tested tree | `mark-tested` | push to `dev`, except `terraform-infra` | the stages | — (the commit status `pipeline / tested`) |
| Build | `build` | every event but the promote pull request | — (beside the stages) | everything after it |
| Pull-request evaluation | `evaluate-pr` | the promote pull request (base `main`, head `dev`), except `terraform-infra` | — | — (its own check on the pull request) |
| Pre-release evaluation | `evaluate-pre` | push to `main` | — (beside the stages and build) | `release` |
| Release | `release` | push to `main` | the stages (or `tested`), `build`, `evaluate-pre` | `deploy` on `main` |
| Deploy | `deploy` | push to `dev` (development), push to `main` when `release` published (production) | the stages (or `tested`), `build`, and `release` on `main` | `verify` |
| Post-deploy verify | `verify` | wherever `deploy` ran | `deploy` | `evaluate-post` |
| Post-release evaluation | `evaluate-post` | push to `main` when `release` published | `verify`, `release` | — |

Each type of test is its own stage, so a failure names the kind of test
that failed. A stage a profile has no use for still appears in the run
and is skipped with its reason in the job summary, never removed. The
required status check is the `test` job, a gate over `lint`, `unit`,
`integration`, `contract` and `security`; its name does not change when
stages are added. Those six jobs are one reusable workflow,
`stages-test.yml`, which `pipeline.yml` calls as one job (see Test stages).

Build and `evaluate-pre` run beside the stages, not after them: build only
packages the commit and `evaluate-pre` reads the code, and neither reads
what the stages make. Nothing ships unless every stage passed: `release`
and `deploy` check that themselves, so an artifact built for a commit whose
tests failed is never taken by anything and expires with the run.

On `dev`, a commit is built, tested, deployed to development and verified
there, and the tree its stages tested is recorded on it. A target with no development environment (a Lambda with no
`lambda-function-name-development`) has `deploy` and `verify` skip
development and say so. On `main`, a commit is built, tested again unless `dev` already tested
its tree (see Testing a tree once), evaluated before release, released,
deployed to production behind the `production` environment, verified and
evaluated after release. A pull request runs the stages and `build` and
deploys nothing. The promote pull request from `dev` into `main` runs only
`evaluate-pr`: its head commit is `dev`'s tip, whose push run ran the stages
on that same commit, and that run's checks (and its `pipeline / tested`
status) show in the pull request's checks beside it. The ruleset on `main`
requires `required.yml` and the review's `finished` check, both of which the
promote runs, so no required check is lost; `terraform-infra` keeps its
stages on the promote pull request, for the plan.

#### Testing a tree once

A promote merges `dev` into `main` as a new commit, and `main` differs from
`dev` only by its release commits: `CHANGELOG.md` and the version files
`.releaserc.json`'s `@semantic-release/git` assets name. So the merge's
tree is never byte-for-byte the tree `dev` tested, but it is that tree plus
the release's own files.

- On a push to `dev`, `mark-tested` records the stages' result (passed or
  failed; nothing when they were cancelled) as the commit status
  `pipeline / tested` on the commit, with the commit's tree hash and the
  pipeline's fingerprint (a hash of this repository's workflows, actions and
  `pipeline.yaml` at the commit the run used).
- On a push to `main`, `tested` takes the merge's second parent (the `dev`
  commit the promote merged) and skips the stages when all of these hold:
  the merge differs from it only in the release's assets, a JSON asset
  only in its version; its `pipeline / tested` status passed; and the
  status names its tree and this same pipeline fingerprint. Otherwise, or
  when anything cannot be read, the stages run as before. `build`,
  `evaluate-pre`, `release` and `deploy` always run from `main`, and the
  artifact is always built on `main` (the release's version is written at
  build).

The record is a commit status, so it needs only the `statuses` permission
every caller already grants. The decision is the `tested-tree` action's
script, which `scripts/test-tested-tree.sh` proves case by case.

Release data reaches every later stage through job outputs in the same
run: `evaluate-post` evaluates the version and commit `release` produced,
never a branch name and never a guess at when a deploy finished.

### Stage contracts

Every stage declares its inputs, outputs and artifacts, and the check that
makes running it twice on the same commit safe. Running any stage twice
produces no second release or deploy. An evaluation stage asks again, and
decides on the evaluation it asked for (see Evaluation stages).

| Stage | Inputs | Outputs and artifacts | Safe to re-run because |
|---|---|---|---|
| `lint`, `unit`, `integration`, `contract` | the commit; the profile's commands; for `integration`, the Postgres service container the caller names; for `contract`, the contract suite the caller names, at the release its lock holds, and the development API | what ran and its result in the job summary, or why the stage had nothing to run | `lint`, `unit` and `integration` change nothing outside the run; `contract` writes only fixed rows the development API upserts, so a second run converges on the first |
| `plan` | the commit; `terraform-infra`'s root, its read-only role and tokens | the plan in the job summary, never as a file | it takes no lock and changes nothing |
| `test` | the results of `lint`, `unit`, `integration`, `contract`, `plan` and `security` | a table of them in the job summary | it only reads them |
| `security` | the commit; the profile's language and package manager | findings in the job summary | it changes nothing outside the run |
| `build` | the commit; the profile's build | `artifact-name`, `artifact-digest`; the artifact (wheel, Lambda zip, container image or site bundle) and its SBOM, kept with the run | an artifact for this commit already in the run is reused, not rebuilt: it is checked against its seal and reported with the same digest |
| `evaluate-pr` | `repo`, `sha` (the pull request's head commit), `phase: pull-request` | as `evaluate-pre` | as `evaluate-pre`; its findings never reach the repository's state on `main` |
| `evaluate-pre` | `repo`, `sha`, `phase: pre-release` | `result` (`pass`, `blocked`, `timeout`, `unsupported` or `not-requested`); the evaluation's ids, `message-id` (the request) and `run-id` (the run its findings are filed under); the findings in the job summary | it only asks for an evaluation and reads it: a re-run asks again and decides on the newest evaluation of (repo, sha, phase) that started after its own request. The API does not yet answer a repeated request with the evaluation it already has, so a re-run costs a second evaluation, filed under its own run |
| `release` | the commit | `published` (true or false), `version`, `tag`, `sha` | a tag already on this commit, or a release commit pushed on top of it, is this commit's release: the stage does not run semantic-release, finishes what is missing (the tag, the GitHub release, the major tag) and reports `published`, so the package publish and the fleet notice that run on it finish too, rather than cutting another. It cuts a release on `main` only |
| `deploy` | `artifact-name`, `artifact-digest`, `environment` (`development` or `production`), `version` | `deployed-version`, `deployed` | it reads what the target runs first and skips when that is already this version; a failed deploy re-runs on its own and takes the same artifact by digest |
| `verify` | `environment`, `version` (deploy's `deployed-version`), `build-version`, `sha` (release's `sha` in production), the profile's check | `verified` (`true`, `false`, or `skipped` when the profile has nothing to verify); a commit status, `pipeline/verify (<environment>)`, on `sha` | it only reads the target, and its record is a commit status, of which the newest of a context is the one that counts |
| `evaluate-post` | `repo`, `version`, `sha` and `published` from `release`'s outputs, `phase: post-release` | `result` (`requested`, `not-requested`, or `skipped` when nothing was published); `message-id` | it only asks: a re-run asks again, and the second evaluation of (repo, sha, phase) is filed under its own run, which Pipeline Health shows in place of the first |

Every later stage consumes the artifact `build` produced, by digest,
through the `fetch-artifact` action (see Build stage). No stage rebuilds it.

Every job declares `timeout-minutes`. Network calls (registry pulls,
package publish, deploys, API calls) retry with backoff. `release` and
`deploy` run in per-repository concurrency groups that never cancel a run
in progress; only the stages before `build` cancel superseded runs, and
only off `main`. `contract` is the exception among them when it runs a
suite: it writes to the development API, so it waits in the one group
every such run in the repository shares and is never cancelled partway. `workflow-checks.yml` fails a change to this repository
that adds a job without `timeout-minutes`.

### Profiles

A profile is a set of inputs: which stages have work, with what tools,
producing what artifact, deployed where, verified how. A repository names
its profile in its caller; the stages resolve what the profile means, and
the repository's inputs override their defaults.

| Profile | Tooling | Integration and contract | Artifact | Deploy | Verify |
|---|---|---|---|---|---|
| `python-service` | uv, ruff, mypy, pytest | Postgres service container where the repository's tests need it; contract suites it consumes | wheel and sdist, with the Lambda zip when it names a handler | AWS Lambda functions, or Railway services | the function is active, its last update succeeded, and its code is the release's zip |
| `api-service` | uv, ruff, mypy, pytest | Postgres service container; the contract suites it provides and consumes | container image | Railway | the deploy record holds the release's image, `/health` answers, and `/version` reports the release or the version its build declares |
| `railway-cron` | uv, ruff, mypy, pytest | Postgres service container where its tests need it | container image | Railway cron services, in production only | the deploy record holds the release's image (the services answer nothing to ask) |
| `python-library` | uv, ruff, mypy, pytest | contract suites against the development API where it ships them | wheel and sdist | published to PyPI after the pipeline by the library's own `publish` job, which also tells the fleet a release is out (see Publishing a Python library) | that job waits until PyPI serves the release (`verify` skips and says so) |
| `astro-site` | Node with npm or pnpm, typecheck, build | the API contract suites the site consumes; end-to-end tests where it has them | site bundle | Cloudflare Pages, uploaded from the pipeline | the site answers, and the upload Pages serves is the release's version and artifact |
| `npm-library` | Node with npm or pnpm, typecheck, lint, tests | contract suites where it ships them | npm package | published to the registry by `release` | the published version resolves |
| `catalog` | the repository's own commands, with uv and the fleet's Python | its own contract suite, by `contract-suite: repository` | none: its catalog is compiled from the release tag | published by the repository's own job after the pipeline | that job's publish (`verify` skips and says so) |
| `terraform-infra` | Terraform fmt and validate, the repository's consistency checks, and a read-only `plan` stage | the task contract suite, by `contract-suite: repository` | none: the plan is made where the credentials are, in `plan` and again in `deploy` (`build` skips and says so) | `terraform apply` from `main`, in production, then each further root (see Terraform) | a fresh plan shows no changes (not yet: `verify` skips and says so) |
| `shared-workflows` | workflow static analysis, the pipeline's fixture repositories | — | — | the release moves the major tag | the fixtures passed before the release (`verify` skips and says so) |

`catalog` is ecosystem-standards: data (the standards catalog) and the
Python scripts that check it, with no package of its own and its version in
`package.json`, which `release` bumps. Its `lint`, `unit` and `integration`
stages run the repository's `lint-commands`, `unit-commands` and
`integration-commands`, from the checkout, with uv and the fleet's Python
(`UV_PYTHON` is `python-version`), so a stage can say
`uv run --no-project --with pyyaml python scripts/validate_catalog.py`; a
stage with no commands is skipped and says so. `lint` has the whole history
and the tags, for a check of which release a change needs. `build`,
`deploy` and `verify` skip and say why: the catalog is compiled and
published by a job of the repository's own after `pipeline`, on
`published`, from the release tag (`v${{ needs.pipeline.outputs.version }}`),
since the catalog must declare the version the release cut; the fleet
evaluation that grades against it then needs that job.

`shared-workflows` is this repository. It works like the rest of the
fleet: changes land on `dev`, where every push runs the self-tests, and
reach `main` through the promotion pull request; a merge to `main`
releases.

### Extension points

A repository may add work only at these points, as inputs or as jobs in
its caller that need the `pipeline` job:

- **Extra checks** in `lint`, `unit` or `integration`, as commands the
  profile runs in that stage (a schema check, `facts check`). A Python
  repository's checks that need the database go in `integration-commands`.
- **Service containers and contract suites** for `integration` and
  `contract`.
- **System packages** a Python repository's tests run, as
  `system-packages`: Ubuntu package names the `unit` and `integration`
  stages install with apt before pytest (ffmpeg, for a service that
  measures audio). The repository's image installs its own copy.
- **Build and deploy targets**: the handler, architecture, function or
  service names the profile deploys, read from the repository's inputs.
- **Post-deploy work**: a caller job after `pipeline` for a step that
  belongs after the new code is live (rebuilding generated pages, a site's
  smoke checks, publishing the standards catalog). It runs in the same run,
  so the one view holds. It lists `pipeline` in its own `needs`, even when
  it also needs another caller job.
- **Publishing a Python library**: the `publish` job a `python-library`
  needs after `pipeline`, which runs the `pypi-publish` action (see
  Publishing a Python library). It is the profile's deploy, in the caller
  only because PyPI accepts no other place for it.
- **Scheduled runs**: a caller may add a `schedule` trigger for work the
  pipeline already defines (a scheduled evaluation), not new stages.

Anything else is drift, and the conformance rules report it.

### Test stages

`stages-test.yml` holds the stages before `build`: `lint`, `unit`,
`integration`, `contract` and `security`, each a job of its own, and
`test`, the gate over them. A `profile` job first resolves the profile
into the tooling each stage runs, and fails on a profile it does not know.

| Stage | Python profiles | Node profiles | `terraform-infra` | `shared-workflows` |
|---|---|---|---|---|
| `lint` | the `python-checks` action's lint checks: `uv lock --check`, `uv sync --locked`, `ruff check`, `ruff format --check`, the type check, Terraform fmt and validate of `terraform-dir` when set, and `facts check` when there is a `facts.yaml` | install from the lockfile (npm or pnpm), then the `typecheck` and `lint` scripts, each where `package.json` has it | `terraform fmt -check`, `init -backend=false` and `validate` | skipped: its lint is workflow static analysis, which the pipeline's `self-test` job runs |
| `unit` | pytest, leaving out the `integration-tests` directory | the `unit-script` script; skipped when `package.json` has none | skipped | skipped |
| `integration` | pytest on the `integration-tests` directory, with the Postgres service container when one is named, then `integration-commands` when set; skipped when the directory does not exist | the `integration-script` script; skipped when `package.json` has none | skipped | skipped |
| `contract` | the named contract suite against the development API; skipped when none is named | the same | the same | the same |
| `plan` | skipped | skipped | a read-only `terraform plan` of `terraform-dir` against the real providers, with the destroy guard (see Terraform) | skipped |
| `security` | `security.yml`, Python with uv | `security.yml`, TypeScript | `security.yml`, Python with pip, which finds no dependencies and says so; the secret scan and static analysis still run | the same as `terraform-infra` |

A skipped stage still runs: it writes why in its job summary and as a
notice on the run, and passes. A stage that ran writes its result and the
commands it ran to its summary, and `test` writes a table of every stage's
result to its own.

#### Inputs

| Input | Default | Meaning |
|---|---|---|
| `profile` | required | The repository's profile, from the Profiles table |
| `working-directory` | `.` | The directory, within the checkout, holding the repository. For this repository's fixtures; consumers leave it |
| `timeout-minutes` | `30` | How long each stage's job may run |
| `python-version` | `3.14` | Python profiles: the runtime the repository deploys to |
| `typecheck` | `uv run mypy src/` | Python profiles: the type check `lint` runs (TEST-012) |
| `unit-pytest-args` | `--cov=src --cov-report=term-missing` | Python profiles: appended to the `unit` pytest |
| `integration-tests` | `tests/integration` | Python profiles: the integration tests' directory |
| `integration-pytest-args` | empty | Python profiles: appended to the `integration` pytest |
| `integration-shards` | `0` | Python profiles: run the `integration` pytest as this many parallel jobs (see Sharding the integration stage). `0` or `1`: one job |
| `lint-commands`, `unit-commands` | empty | `catalog`: the shell commands the stage runs; empty skips it |
| `integration-commands` | empty | `catalog`: the stage's commands. Python profiles: shell commands `integration` runs after its pytest, in the same job: the synced environment and uv, the Postgres service container (its id in `POSTGRES_CONTAINER_ID`, for a `docker exec` of its own client tools) and Node at `node-version` with corepack. For checks that need the database, such as a schema comparison or a black-box suite against the running app. Empty runs none |
| `postgres-image` | empty | The `integration` stage's Postgres service container, by exact tag or digest (the fleet's APIs use `pgvector/pgvector:pg16`). Empty starts none; an image with no tag, or `:latest`, fails the stage |
| `postgres-database` | `pipeline_test` | The container's database. It must end in `_test` |
| `terraform-dir` | empty | A Python repository's Terraform directory, checked in `lint`; for `terraform-infra`, the directory to check (empty: the repository) |
| `terraform-version` | `1.16.2` | Match what applies it from the workstation, so fmt agrees |
| `terraform-roots` | empty | `terraform-infra`: further roots validated in `lint` and applied after `terraform-dir` (see Terraform) |
| `terraform-prepare-commands` | empty | `terraform-infra`: shell commands run before `init` in `lint` and `plan` (and in the apply) |
| `doppler-identity` | empty | `terraform-infra`: a Doppler service account identity; `plan` and the apply trade GitHub's OIDC token for a short-lived token of it, in place of any `DOPPLER_TOKEN` line of their credentials. Empty: the lines alone |
| `aws-plan-role-arn`, `aws-region` | empty | `terraform-infra`: the read-only role `plan` assumes. Empty: no AWS credentials |
| `node-version` | `22` | Node profiles: the Node release line |
| `unit-script` | `test` | Node profiles: the script `unit` runs |
| `integration-script` | `test:integration` | Node profiles: the script `integration` runs |
| `contract-suite` | empty | `common-python-utils` for the fleet's shared contract suite; `repository` for the repository's own (below); empty for none |
| `contract-commands` | empty | `repository`: the shell commands that run the repository's own suite, from the checkout |
| `contract-key-env` | `CONTRACT_SUITE_API_KEY` | `repository`: the variable the suite reads the key from. Empty: the suite takes no key |
| `contract-suite-version` | empty | The common-python-utils release whose suite runs. Empty: the one the repository's `uv.lock` holds. A repository with no such entry (a Node repository) sets it |
| `contract-api-url` | `https://dev-api.kaianolevine.com` | The development API. A production host is refused |
| `sbom` | `true` | Have `security` generate and retain a CycloneDX SBOM |

| Secret | Meaning |
|---|---|
| `CONTRACT_SUITE_API_KEY` | The development API's key the suite writes with (`dev_...`). Needed when `contract-suite` is set, unless a repository's own suite takes none; without it the stage fails rather than passing unrun |

#### Integration databases

With `postgres-image` set, `integration` starts that image as a service
container and exports its address as both `TEST_DATABASE_URL` and
`DATABASE_URL`:
`postgresql://postgres:postgres@localhost:5432/<postgres-database>`. Those
are the names the fleet's integration suites read, and the address passes
their guards (local, database named `*_test`). An API whose suite defaults
to its own database name passes that name as `postgres-database`
(`kaianolevine_test`, `deejaytools_test`).

#### Sharding the integration stage

With `integration-shards` above 1 (Python profiles), the integration stage's
pytest runs as that many `integration shard` jobs side by side, each with a
Postgres service container of its own, so the suites' row locks and their
`*_test` guard are untouched:

- **Split by file.** The test files the stage's arguments name
  (`integration-tests` and the paths in `integration-pytest-args`; a test
  file is what pyproject's `python_files` says, or pytest's default
  `test_*.py` and `*_test.py`) are sorted, and shard *i* takes every file
  whose place in the list is *i* modulo the count. Every file runs in
  exactly one shard, and the same tree splits the same way. Options and
  their values go to every shard.
- **One floor.** A shard's coverage is not held to the floor
  (`--cov-fail-under=0`). The `integration` job then checks that every
  shard passed and every test file ran in exactly one shard, combines the
  shards' coverage, and holds it to the repository's floor once: its
  `[tool.coverage.report] fail_under`, or the `--cov-fail-under` its
  arguments name.
- **"Re-run failed jobs" works.** GitHub re-runs only the shards that
  failed. The `integration` job takes each shard's newest result from any
  attempt of the run, so the shards that passed before still count. Results
  are kept for one day; after that, re-run all jobs.
- **Extra checks beside the shards.** `integration-commands` run as their
  own `integration-checks` job beside the shards, with the synced
  environment, uv, its own Postgres service container, Node and the system
  packages, rather than after a pytest.

`integration` is still the stage's job and the `test` gate's input, so no
check name changes. Without `integration-shards` the stage is one job, as
before. The split is the `integration-shard` action's script, which
`scripts/test-integration-shard.sh` proves case by case, and the self-test
runs the api-service fixture in two shards.

#### The contract suite

`contract-suite: common-python-utils` runs `contract/` from
common-python-utils: every endpoint in the fleet's catalog, called through
the typed client the cogs use, against the development API. The suite is
not part of the library's wheel, but its sdist on PyPI ships it with the
suite's own `uv.lock`, so the stage fetches the sdist of the release the
repository's `uv.lock` holds, checks it against the hash that lock records,
and runs `uv run pytest contract`. The suite is then the one written for
the client this repository runs.

It writes fixed rows to the development API, so it runs only with a
development key, refuses a production host before anything is fetched (and
the suite's own guards refuse one again), and waits in one concurrency
group, `contract-dev-kaiano-api`, which no run cancels partway.

`contract-suite: repository` runs the repository's own suite instead: the
one common-python-utils keeps in `contract/`, the catalog publish
ecosystem-standards tests, the task endpoints infra tests. The stage runs
`contract-commands` from the checkout, with the fleet's uv and Python
(`UV_PYTHON` is `python-version`), `CONTRACT_API_URL` set to the
development API, and the `CONTRACT_SUITE_API_KEY` secret exported under the
name the suite reads (`contract-key-env`; empty for a suite that takes no
key). The same production-host refusal and the same concurrency group
apply. A repository whose suite writes with a key of its own (not the
contract-suite key) keeps it as a repository secret named
`CONTRACT_SUITE_API_KEY`, which takes precedence over the organisation's:

```yaml
      contract-suite: repository
      contract-commands: uv run --no-project --with pyyaml python -m unittest discover -s tests/contract -v
      contract-key-env: ECOSYSTEM_STANDARDS_API_KEY_DEV
```

#### uv

Every stage installs the uv release `uv_version` in `pipeline.yaml`
names, and nothing else states it. The `setup-uv` action and the
`python-checks` action (and so `python-test.yml`) read it through
`.github/actions/setup-uv/uv-version.sh`. A repository's
`[tool.uv] required-version` is a range that must hold that release; one
that does not fails at its first uv command, which is the signal to move
one or the other.

#### How pipeline.yml composes them

`pipeline.yml` calls this workflow as one job, with `$/` so a caller
pinned to a tag runs the stages from that same tag. `build` (see Build
stage) runs beside it, and `release` and `deploy` need it:

```yaml
jobs:
  stages:
    uses: $/.github/workflows/stages-test.yml
    with:
      profile: ${{ inputs.profile }}
      # and every other stages-test.yml input, by the same name
    secrets:
      CONTRACT_SUITE_API_KEY: ${{ secrets.CONTRACT_SUITE_API_KEY }}
  build:
    uses: $/.github/workflows/stages-build.yml
    with:
      profile: ${{ inputs.profile }}
  release:
    needs: [stages, build, evaluate-pre]
    # runs only when the stages passed (or dev's run passed them on this tree)
```

In a repository's run the gate reports as `pipeline / stages / test`.
`stages-test.yml` can also be called on its own, as in the comment at the
top of that file; a repository on the pipeline calls `pipeline.yml`
(CD-041).

### Build stage

`stages-build.yml` is the `build` stage: one job, `build`, that makes the
commit's one artifact, seals it with a digest, generates its SBOM and keeps
both with the run. Every stage after it takes the artifact by name and
digest instead of building again, so what is released and deployed is the
thing that was built and tested.

| Profile | Artifact (directory in it) |
|---|---|
| `python-library` | `uv build`: the wheel and sdist (`dist/`) |
| `python-service` | the wheel and sdist (`dist/`), and with `lambda-handler` set, the Lambda zip and `target.json`, what it was built for (`lambda/`). With `lambda-functions`, the one zip serves every function's handler, each probed, and `target.json` lists them (see Several Lambda functions) |
| `api-service` | the container image from the `Dockerfile`, built with the build argument `SOURCE_COMMIT`, the commit, for a Dockerfile that declares `ARG SOURCE_COMMIT` to report (an image deploy has no platform variable naming it), and saved as a docker-archive tarball with its image ID (`image/`). It is never pushed; a deploy pushes what it takes |
| `railway-cron` | the container image, as `api-service` |
| `astro-site` | the site the `build` script writes to `dist`, as one tarball (`site/`), with the site's Pages Functions compiled into it when it has a `functions/` directory (see Pages Functions, below) |
| `npm-library` | `npm pack` (or `pnpm pack`), after the `build` script where there is one (`package/`) |
| `catalog` | none: skipped and says why. The catalog is compiled and published from the release tag after the pipeline |
| `terraform-infra` | none: skipped and says why. The artifact is the reviewed plan, and a plan needs the state backend and the providers' credentials, which the build stage does not hold |
| `shared-workflows` | none: skipped and says why. The release moves the major tag |

The Lambda zip is made by the `lambda-zip` action, which `lambda-deploy.yml`
also runs when it is not given an artifact, so the zip and its three guards
(see Shared Lambda deploy) are one piece of code wherever it is built.

**Version.** The build's version is the one the files declare, in
`pyproject.toml` or `package.json`, with `+g` and the commit's first 12 hex
digits: `1.4.0+g0123456789ab`. It labels the artifact.

On a push to `main` the run goes on to release what it builds, and the
release commit that writes the new version is made only after the build. So
`pipeline.yml` passes `release: true`, and the stage first writes the coming
release's version into the version files with the `release-version` action:
what is built, and so what is deployed, reports the release it ships as. The
version comes from the release stage's own tooling (`release-state.sh`, then
a dry run of the locked semantic-release with the repository's
commit-analyzer settings) against a local copy of the history, so the stage
needs no write token. The files are written by the repository's own
`prepareCmd` in `.releaserc.json`, as the release commit writes them, and the
stage fails if the build would then declare anything else. A re-run after the
release was cut finds that release and builds, or reuses, the same version. A
push with nothing to release, and every run off `main`, builds the files
exactly as the commit has them. `scripts/test-release-version.sh` proves each
case.

**Build-time values.** A site bakes some values into its bundle when it
is built (its API's URL, its Clerk publishable key), and they differ per
environment. `pipeline.yml` takes them as `site-build-env` for production
and `site-build-env-development` for every other build, and passes the
build stage the one for the run's branch: `main`'s run builds the
production site, `dev`'s and a pull request's the development one. Each run
still builds once and deploys what it built, to the one environment its
branch deploys to. The values reach the build script only, not the
install. On a push an empty value fails the stage, since that build may be
deployed; on a pull request, whose build is never deployed, it warns, so
a run Dependabot starts, which may not see the repository's variables,
still passes. They are public by nature, written into the
bundle and shown in the run's inputs, so a caller passes them from
repository variables (`${{ vars.NAME }}`), never secrets.

**Pages Functions.** A site with Cloudflare Pages Functions (a
`functions/` directory, such as `functions/api/calendar.ts`) has them
compiled into its bundle after the `build` script runs, with the locked
wrangler the deploy stage uploads with (`wrangler pages functions build`,
in the `pages-functions` action): `_worker.js/index.js`, one Worker holding
every Function and everything it imports (the site's own sources, its npm
dependencies), and `_routes.json`, the routes it serves. That is the form in
which Pages takes Functions uploaded with a site rather than found beside it,
and the deploy uploads only the bundle, with no checkout. So the Functions
are part of the sealed artifact: a change to one changes the artifact's
digest, and the deploy redeploys. The same sources give the same bytes (the
one comment wrangler fills with a random temporary file's name is fixed). A
site with no `functions/` builds exactly as before, and a site whose build
already writes a `_worker.js` or `_routes.json` of its own is refused rather
than overwritten. `scripts/test-pages-functions.sh` proves each case.

**Digest.** The artifact's directory is sealed with `SHA256SUMS`, the
SHA-256 of every file in it by path, and `artifact-digest` is
`sha256:` and the SHA-256 of that manifest. One digest covers an artifact of
several files as well as one of a single file, and a changed, missing or
added file changes it. The `artifact-digest` action seals and checks; the
work is its `artifact-digest.sh`, which `scripts/test-artifact-digest.sh`
proves against each way an artifact can be wrong.

**Reuse.** Before building, the stage looks in the run for an artifact of
this name, which holds the commit's sha. One that is there (a re-run, or a
second call) is downloaded, checked against its seal and reported with the
same digest, and nothing is rebuilt. An SBOM missing from an earlier attempt
is made again from the artifact's bytes.

**SBOM.** syft, at the release `security.yml` pins, describes the artifact
itself: the image's layers, or the archives unpacked (the Lambda zip holds
every dependency's metadata). It is uploaded as `<artifact-name>-sbom` from
the same job as the build, and kept for every build as ecosystem-standards
SEC-005 asks, with the retention `security.yml` gives its own SBOM.

| Input | Default | Meaning |
|---|---|---|
| `profile` | required | The repository's profile |
| `working-directory` | `.` | As for `stages-test.yml` |
| `timeout-minutes` | `30` | How long the build job may run |
| `python-version` | `3.14` | Python profiles: the runtime the repository deploys to |
| `node-version` | `22` | Node profiles: the Node release line |
| `build-script` | `build` | `astro-site`: the script that builds the site. `npm-library`: run before packing when `package.json` has it |
| `site-dir` | `dist` | `astro-site`: where the build script writes the site |
| `functions-dir` | `functions` | `astro-site`: the Pages Functions directory. When it exists, its Functions are compiled into the bundle; when it does not, the bundle is the built site alone |
| `site-build-env` | empty | `astro-site`: the build script's environment, one `NAME=value` a line (below) |
| `dockerfile` | `Dockerfile` | `api-service`: the image's Dockerfile |
| `lambda-handler` | empty | `python-service`: `module.function`, as `handler` in `infra/worker.tf`. Empty, no Lambda zip |
| `lambda-functions` | empty | `python-service`: several functions from one package, instead of `lambda-handler` (see Several Lambda functions). The build reads only their handlers and triggers |
| `lambda-architecture` | `x86_64` | `python-service`: as `architectures` in `infra/worker.tf` |
| `lambda-trigger` | `sqs` | `python-service`: `sqs` or `schedule`, what invokes the function |
| `lambda-strip` | empty | `python-service`: top-level paths left out of the zip |
| `syft-version` | `1.29.1` | The SBOM's syft, as `security.yml` pins it |

| Output | Meaning |
|---|---|
| `artifact-name` | The artifact's name in the run; empty when the profile builds nothing |
| `artifact-digest` | `sha256:<hex>` of its `SHA256SUMS` |
| `sbom-name` | The SBOM artifact's name |
| `version` | The build's version, above |
| `reused` | `true` when the artifact was taken from earlier in the run |

#### Taking the artifact

A stage after `build` takes the artifact with the `fetch-artifact` action,
which downloads it from the run by name and fails unless its digest is the
one `build` reported:

```yaml
      - uses: $/.github/actions/fetch-artifact
        id: artifact
        with:
          name: ${{ needs.build.outputs.artifact-name }}
          digest: ${{ needs.build.outputs.artifact-digest }}
      # the verified artifact is in ${{ steps.artifact.outputs.path }}
```

`release.yml` and `lambda-deploy.yml` take `artifact-name` and
`artifact-digest` inputs and do this themselves. Without them they behave
as they always have. `release.yml` points `PIPELINE_ARTIFACT_DIR` at the
artifact for semantic-release, so a repository's publish step can ship it.
`lambda-deploy.yml` deploys the artifact's `lambda/worker.zip` instead of
building one, and refuses it unless `target.json` names the handler,
architecture, Python and trigger the deploy is for.

### Deploy stage

`stages-deploy.yml` is the `deploy` stage: it takes the build's artifact by
digest and puts it on the profile's target. Once a repository is on the
pipeline its platform's branch auto-deploy is off (see Moving a
repository's deploys onto the pipeline, below), and this stage is the only
thing that changes what runs.

| Profile | Target | How |
|---|---|---|
| `python-service` with `lambda-handler` | AWS Lambda | `lambda-deploy.yml` with the artifact's `lambda/worker.zip` (see Shared Lambda deploy). In development with no `lambda-function-name`, none: there is no development function, and the stage skips and says so |
| `python-service` with `lambda-functions` | AWS Lambda, several functions | `lambda-deploy.yml` once for each function the environment has, each with its own role (see Several Lambda functions) |
| `api-service` | Railway | the artifact's image pushed to GHCR as the deploy record, and the run's commit uploaded to the Railway service, which builds it from the same Dockerfile |
| `railway-cron` | Railway, several cron services | as `api-service`, to each service in `railway-services` in turn, in production only: development has no environment and the stage skips and says so. It refuses to start inside `railway-blocked-window` |
| `astro-site` | Cloudflare Pages | `wrangler pages deploy` of the site bundle, with the Pages Functions the build compiled into it |
| `python-library` | none: skipped and says why | the library's own `publish` job puts the artifact on PyPI after the pipeline (see Publishing a Python library) |
| `npm-library` | none: skipped and says why | `release` publishes it |
| `terraform-infra` | Terraform state, from `main` only | plan again under the lock, refuse destroys the merged pull request did not allow, apply, then apply each of `terraform-roots`; development has nothing to apply and skips (see Terraform) |
| `shared-workflows` | none: skipped and says why | the release moves the major tag |
| `catalog` | none: skipped and says why | the repository's own job publishes the catalog after the pipeline |
| `python-service` without `lambda-handler` | none yet: skipped and says why | a Railway worker would deploy an image, and this profile's artifact holds none |

**Environments.** `development` deploys from `dev` and takes any version,
usually the build's (`1.4.0+g0123456789ab`). `production` deploys from
`main`, takes only a release's `X.Y.Z`, and runs in the GitHub Environment
named `production`, so that environment's protection rules and secrets
apply. `pipeline.yml` runs it on `main` only when `release` reports
`published`. The stage refuses any other pairing (production from `dev`, a
build version in production, development from a pull request) before it
fetches anything.

**Skip when already deployed.** Before deploying, the stage reads what the
target runs and skips when that is already this version, with the reason in
the job summary and as a notice. The decision is `deploy-decision.sh`, in
the `deploy-decision` action, which `scripts/test-deploy-decision.sh` proves
case by case: the same version is skipped (even from another build of it,
which it says), a target that records no version is compared by the
artifact's identity, and anything else deploys. What each target reports:

| Target | What it runs | Read from |
|---|---|---|
| Lambda | the zip, by its CodeSha256 | `aws lambda get-function`. The deploy role can read it but cannot tag the function, so the function records no version |
| Railway | the image, by its config digest | the GHCR tag `<environment>-deployed`, which the stage moves only after Railway reports the new deployment healthy |
| Cloudflare Pages | the version and the artifact's digest | the deployment's commit message, `pipeline-deploy version=<version> artifact=<digest>`: the production deployment the project serves, or the newest successful deployment of the development branch |

**Re-run on its own.** A failed deploy job is re-run with "Re-run failed
jobs": it fetches the same artifact from the run by digest and rebuilds
nothing, and because it reads the target first, a deploy that landed before
the failure is not done twice.

**Railway.** A Railway service on the pipeline has no source of its own:
its `.railway/railway.ts` declares no `github()` and no `image()`, so it has
no branch to deploy from and changes only when the stage deploys it. The
stage pushes the artifact's image to GHCR under its version (`1.4.0`, or
`1.4.0_g0123456789ab` in development, since a tag cannot hold `+`) and
checks the pushed config digest is the artifact's; in production writes the
release's version into the commit's version files, as the build stage did
(see Build stage, "Version"); sets `SOURCE_COMMIT` on
the service, without a deploy, to the run's commit (Railway passes it to the
Dockerfile's `ARG SOURCE_COMMIT`); uploads that commit with the Railway CLI
(`railway up --detach`, the release pinned and checksummed in
`.github/actions/railway-cli`) under the environment's project token; waits
until Railway reports the deployment `SUCCESS`; and only then moves
`<environment>-deployed`, the record the next run reads.

Railway builds the image again from the same files and Dockerfile, so what
runs is a rebuild of what was tested, not the tested image itself. The
tested image would need Railway to pull it, and a private GHCR package can
be pulled only with registry credentials on the service, which Railway
offers on its Pro plan alone. On Pro, the service's source can become
`image("ghcr.io/<owner>/<repo>:<environment>")` with credentials, and the
stage would move that tag and ask for a deployment instead of uploading.

**Railway cron services.** A `railway-cron` repository (db-ops) is one
image that runs as several Railway cron services, in production alone.
The deploy is the `api-service` one, made for each service in
`railway-services` in turn: the image goes to GHCR, the commit is uploaded
to each service and must report its deployment `SUCCESS` before the next,
and only then does `production-deployed` move. A failure leaves the record
where it was, so a re-run deploys every service again. A deploy restarts a
service's run in progress, so with `railway-blocked-window` set (db-ops'
drill window) the stage refuses to start inside it and says when to re-run.
The services keep no source of their own, as an API's do, and their IaC
stays with `railway-plan.yml` and `railway-apply.yml`.

**Cloudflare Pages.** The stage uploads the site bundle with the wrangler
locked in `tools/wrangler` (an exact version and its `package-lock.json`,
moved by Dependabot) and installed by `.github/actions/wrangler`, as the
project's production
branch (`main`) in production and as `dev` in development. A `dev` upload
serves at `dev.<project>.pages.dev`, where infra points the sites' `dev.`
domains. The upload carries the commit and the message above.

| Input | Default | Meaning |
|---|---|---|
| `profile` | required | The repository's profile |
| `environment` | required | `development` or `production` |
| `version` | required | `release`'s `version` in production; `build`'s `version` in development |
| `artifact-name`, `artifact-digest` | empty | The build stage's outputs. Needed by every profile that deploys |
| `target` | `live` | `fake` is the self-test's stand-in: it records in the run and deploys nowhere. Consumers leave it |
| `timeout-minutes` | `30` | How long the deploy job may run |
| `lambda-handler`, `lambda-architecture`, `lambda-trigger`, `python-version`, `lambda-strip` | as `stages-build.yml` | `python-service`: what the zip was built for; `lambda-deploy.yml` refuses an artifact built for anything else |
| `lambda-functions` | empty | `python-service`: several functions, each deployed with the name and role it has in this environment (see Several Lambda functions) |
| `aws-role-arn`, `aws-region`, `lambda-function-name` | empty | `python-service`: the function for this environment, from the cog's `terraform output` |
| `railway-service` | empty | `api-service`: the service's name in the project the token is scoped to |
| `image-repository` | `ghcr.io/<owner>/<repo>` | `api-service`: where the image is pushed and the service pulls from; on `ghcr.io` |
| `railway-deploy-minutes` | `15` | `api-service`, `railway-cron`: how long to wait for Railway to report each deployment healthy |
| `railway-services` | empty | `railway-cron`: the cron services the image runs as, whitespace-separated |
| `railway-blocked-window`, `railway-blocked-window-reason` | empty | `railway-cron`: `<DD> <HH>-<HH>` in UTC when a deploy would stop scheduled work (db-ops' drill), as `railway-apply.yml`'s `blocked-window`; the deploy refuses to start inside it |
| `pages-project`, `cloudflare-account-id` | empty | `astro-site`: the Pages project and its account |
| `pages-production-branch`, `pages-development-branch` | `main`, `dev` | `astro-site`: the branch each environment uploads as |
| `node-version` | `22` | `astro-site`: the Node wrangler runs on |

| Secret | Meaning |
|---|---|
| `railway-token` | `api-service`: a Railway project token scoped to this environment (`RAILWAY_TOKEN` for production, `RAILWAY_TOKEN_DEVELOPMENT` for development), never an account or workspace token |
| `cloudflare-api-token` | `astro-site`: a token with Cloudflare Pages: Edit on the account |

| Output | Meaning |
|---|---|
| `deployed-version` | The version the target runs after the stage, deployed now or already there; empty when the profile deploys nothing |
| `deployed` | `true` when this run changed the target |

The calling job grants `contents: read`, `id-token: write` (the Lambda
deploy's OIDC role) and `packages: write` (the GHCR push) whatever its
profile: GitHub checks a reusable workflow's permissions before any job's
`if`. In `pipeline.yml`:

```yaml
  deploy:
    needs: [build, release]
    if: >-
      always() && needs.build.result == 'success' &&
      ((github.ref == 'refs/heads/dev' && github.event_name == 'push') ||
       (github.ref == 'refs/heads/main' && needs.release.outputs.published == 'true'))
    permissions:
      contents: read
      id-token: write
      packages: write
    uses: $/.github/workflows/stages-deploy.yml
    with:
      profile: ${{ inputs.profile }}
      environment: ${{ github.ref == 'refs/heads/main' && 'production' || 'development' }}
      version: ${{ github.ref == 'refs/heads/main' && needs.release.outputs.version || needs.build.outputs.version }}
      artifact-name: ${{ needs.build.outputs.artifact-name }}
      artifact-digest: ${{ needs.build.outputs.artifact-digest }}
      # and the repository's target inputs
    secrets:
      railway-token: ${{ github.ref == 'refs/heads/main' && secrets.RAILWAY_TOKEN || (github.ref != 'refs/heads/main' && secrets.RAILWAY_TOKEN_DEVELOPMENT) || '' }}
      cloudflare-api-token: ${{ secrets.CLOUDFLARE_PAGES_API_TOKEN }}
```

**What a running service reports.** In production, the release it was
deployed as (see Build stage, "Version"); in development, the version its
commit declares, which every build of that version shares. That is why the
skip check reads the target's own record of the artifact (its image, its zip,
its upload) rather than the service's version endpoint, and why `verify`
reads that record too (see Verify stage).

#### Several Lambda functions

A repository that ships several Lambda functions from one package and one
release (deejay-cog's worker, fingerprint, library and intake) names them
in `lambda-functions` instead of `lambda-handler`, `lambda-function-name`
and `aws-role-arn`: a JSON array, one object a function.

```yaml
      lambda-architecture: x86_64
      aws-region: ${{ vars.AWS_REGION }}
      lambda-functions: >-
        [{"handler": "deejay_cog.worker.lambda_handler",
          "function-name": "${{ vars.AWS_FUNCTION_NAME }}", "role-arn": "${{ vars.AWS_DEPLOY_ROLE_ARN }}"},
         {"handler": "deejay_cog.intake_worker.lambda_handler", "trigger": "schedule",
          "function-name": "${{ vars.AWS_INTAKE_FUNCTION_NAME }}", "role-arn": "${{ vars.AWS_INTAKE_DEPLOY_ROLE_ARN }}"}]
```

| Key | Meaning |
|---|---|
| `handler` | `module.function`, as the function's `handler` in infra. Required |
| `trigger` | `sqs` or `schedule`, what the function's probe is (see Shared Lambda deploy). Empty: `lambda-trigger` |
| `function-name`, `role-arn` | production's function and its CI deploy role |
| `function-name-development` | development's function. Empty or absent: none, and development skips this function |
| `role-arn-development` | development's deploy role. Empty or absent: `role-arn` |

What the functions share stays shared: `lambda-architecture`, `python-version`,
`lambda-strip` and `aws-region`. Each function keeps its own deploy role;
none is widened into one for all.

- **Build.** One zip serves every function, since they are one package.
  Each handler must be at the zip's root and answer its probe in Lambda's
  own image, as a single handler does; the import walk runs once for the
  package. `target.json` lists every handler with its trigger, and a
  deploy of any one of them takes the zip.
- **Deploy.** `lambda-deploy.yml` runs once for each function the
  environment has, as a matrix (`deploy / lambda (<function>)`), each with
  that function's role, each reading its code checksum first and skipping
  when it already runs the zip. A failed function is re-run on its own;
  the others are not deployed twice. `lambdas-result` reports `deployed`
  when any function took the zip.
- **Verify.** Each function is asked in a job of its own until it runs
  the zip, and the verify job records the release as verified only when
  every one of them does; a function left behind fails the stage and raises
  the alarm, naming the functions.

The spec is read by the `lambda-functions` action, which
`scripts/test-lambda-functions.sh` proves. A single function keeps the
single-function inputs, unchanged.

#### Terraform

`terraform-infra` (infra) cuts no release: `main` is what is applied. Its
run is the same graph, with these differences.

- **`plan`**, a test stage, on every event: `terraform-prepare-commands`
  (files the configuration reads that are not committed), then `init` and
  `plan -lock=false -detailed-exitcode` of `terraform-dir`, with the
  read-only role `aws-plan-role-arn`, a token of the read App
  (`TERRAFORM_PLAN_APP_CLIENT_ID`, `TERRAFORM_PLAN_APP_PRIVATE_KEY`) as the
  GitHub provider's `GITHUB_TOKEN`, and the read-only provider tokens in
  `TERRAFORM_PLAN_ENV`, one `NAME=value` a line (with `doppler-identity`,
  `DOPPLER_TOKEN` is a short-lived token traded for GitHub's OIDC token
  instead). The plan is the job
  summary; the plan file never leaves the job, since a saved plan holds
  sensitive values in the clear. A plan that destroys or replaces anything
  fails unless the pull request (on a push, the one the commit came from)
  is labelled `allow-destroy`. `test` needs it, so it gates a merge.
- **`lint`** runs `terraform-prepare-commands` (validate evaluates the
  configuration's file functions), then fmt and validate of `terraform-dir` and of each of
  `terraform-roots`, then the repository's `lint-commands` (infra's
  consistency checks against the repositories whose constants it copies).
- **`evaluate-pre` and `release`** skip: there is no release to gate.
- **`deploy`**, on a push to `main`, in the `production` environment: plan
  again under the lock and apply with `aws-apply-role-arn` and the write
  App (`TERRAFORM_APPLY_APP_*`) and `TERRAFORM_APPLY_ENV`, all three
  secrets of the `production` environment, which the apply job alone runs
  in. The destroy guard is applied again to the plan actually applied,
  against the merged pull request's labels. Then
  `terraform-apply-followup-commands` (infra files a board task for each
  new alert subscription), whose failure only warns. Then each of
  `terraform-roots` is planned and applied, on every run, after the root or
  in its place when the root had nothing to apply: infra's `rulesets/`
  reads `pipeline.yaml` from this repository's `main`, which changes with
  no change in infra. One apply at a time, never cancelled. A push to
  `dev` deploys nothing and says so: there is one state, and every commit
  is planned.
- **`verify`** skips and says so, and **`evaluate-post`** asks for the
  repository's evaluation of the commit on `main` once it is applied (or
  had nothing to apply) and verified.

**Moving infra onto the pipeline.** infra applies the `pipeline-main`
ruleset that would hold its own `main`, so the order keeps it able to
apply at every step:

1. Release this repository with the profile, and give infra its secrets by
   these names: `TERRAFORM_PLAN_*` as repository secrets,
   `TERRAFORM_APPLY_*` as `production` environment secrets.
2. Move infra's `ci.yml` onto the pipeline with `infra` still out of
   `on_pipeline`, so the ruleset does not yet hold it. Its first run on
   `main` must plan, apply the root, apply `rulesets/` and evaluate. Its
   old `terraform.yml` goes in the same change.
3. Only then add infra to `on_pipeline` here. The next infra run on `main`
   applies `rulesets/`, which puts infra under `pipeline-main`.
4. If that ever leaves infra unable to merge (a required workflow that
   cannot pass), take it back out of `on_pipeline` here, which this
   repository's own release can do, and re-run infra's last `main` run:
   its `rulesets/` apply releases it. The promote App remains the ruleset's
   bypass for a release commit.

### Verify stage

`stages-verify.yml` is the `verify` stage: after `deploy`, it asks the
target, and only reads it, whether it runs this release. It asks again with
backoff until the answer is yes or the time is up. A timeout fails the job,
posts to the Discord errors channel and records the release as not
verified.

**What "verified" means.** A service in production reports its release (see
Deploy stage, "What a running service reports"). On `dev`, every build
reports the version its commit declares, whichever commit that is. So the stage does not take a service's word for the
release alone. For each target it reads the deploy record, which ties the
release to the exact artifact, and then asks the running target itself:

| Target | Verified when | What it rules out |
|---|---|---|
| Railway (`api-service`) | the GHCR deploy record `<environment>-deployed` holds the image pushed for this version (the deploy stage moves it only after Railway reports that deployment healthy), and then, at `url`, `/health` answers `{"status": "ok"}` and `/version` reports one of: the release, the build's version, or what the build declares (the build's version without its `+g` part) | a record left on another image; a service down or unhealthy at its public address; an older build still answering (in production, the previous deploy reports the previous release) |
| Railway cron services (`railway-cron`) | the GHCR deploy record `production-deployed` holds the image pushed for this version. The deploy stage moved it only after every service reported its deployment healthy; a cron service has no endpoint to ask | a record left on another image |
| Lambda (`python-service`) | `get-function-configuration` reports the function `Active`, its `LastUpdateStatus` `Successful`, and its `CodeSha256` that of the artifact's zip. With `lambda-functions`, every function the environment has, each asked in a job of its own with its own role; the stage's record is verified only when all of them are | an update still in progress or failed; any other code; one function left behind |
| Cloudflare Pages (`astro-site`) | the site at `url` answers, and the deployment Pages serves in the environment carries `pipeline-deploy version=<this version> artifact=<this digest>` | a site that does not answer; a Git build or another upload being served |
| npm (`npm-library`) | the published version resolves on the registry, in production. In development nothing is published, and the stage skips and says so | a release whose publish did not land |
| PyPI (`python-library`) | nothing: the stage skips and says why. The library's `publish` job runs after the pipeline and waits until PyPI serves the release before it passes | |
| `terraform-infra`, `shared-workflows`, `catalog` | nothing: the stage skips and says why | |

In production the build declares the release, so the service check there
accepts the release alone. `/health` is polled because it is the
fleet's liveness probe: it answers with no auth and no database query, so
the stage touches no dependency of the service.

**Polling.** The decisions are `verify-decision.sh` in the `verify-decision`
action: which versions count, how a report compares, the backoff (from
`poll-initial-seconds`, doubling, capped at `poll-max-seconds`), and the
poll, which gives up once waiting again would pass
`verify-timeout-seconds`. What each target reports is `probe.sh` beside
it. `scripts/test-verify-decision.sh` proves both case by case, the probes
against a local server standing in for each target.

**The record.** Verified or not, the stage writes a commit status on `sha`,
the release's commit in production: context `pipeline/verify (<environment>)`,
`success` or `failure`, with the version and the reason in its description
and the run as its link. It is read by ref, so it can be read
from the release tag
(`GET /repos/<owner>/<repo>/commits/<tag>/statuses`, newest of the context
first). A commit status was chosen over a GitHub deployment status, which
would need a deployment the pipeline does not make, and over a check run,
which `GITHUB_TOKEN` can only attach to whatever check suite it lands in.
Re-running the stage writes a newer status, and the newest is the one that
counts.

**The alarm.** On a timeout the stage posts the repository, version,
environment, reason and run to the `discord-webhook-url` secret, the errors
channel's webhook. The fleet keeps that webhook as
`DISCORD_WEBHOOK_URL_ERRORS`, the name the API reads it by; it must also be
a GitHub secret of the organisation for workflows to use it. Without it the
stage warns that it could not post, and still fails.

| Input | Default | Meaning |
|---|---|---|
| `profile` | required | The repository's profile |
| `environment` | required | `development` or `production`, where `deploy` ran |
| `version` | required | The deploy stage's `deployed-version` |
| `build-version` | empty | The build stage's `version`; empty: `version` |
| `sha` | the run's commit | The commit the record is written on: `release`'s `sha` in production |
| `target` | `live` | `fake` is the self-test's stand-in. Consumers leave it, and `expect-failure` and `fake-serves`, which only it takes |
| `timeout-minutes` | `20` | How long the verify job may run |
| `verify-timeout-seconds` | `600` | How long to keep asking the target |
| `poll-initial-seconds`, `poll-max-seconds` | `5`, `60` | The backoff between attempts |
| `url` | empty | `api-service`: the service's base URL in the environment (required). `astro-site`: the site's URL; empty, the project's `pages.dev` address for the environment |
| `health-path`, `version-path` | `/health`, `/version` | `api-service`: where it answers |
| `image-repository` | `ghcr.io/<owner>/<repo>` | `api-service`: as the deploy stage's |
| `artifact-name`, `artifact-digest` | empty | `python-service`: the zip to compare. `astro-site`: the digest the served upload must carry |
| `lambda-handler`, `aws-role-arn`, `aws-region`, `lambda-function-name` | empty | `python-service`: as the deploy stage's. The deploy role can read the function's configuration |
| `pages-project`, `cloudflare-account-id`, `pages-development-branch` | empty, empty, `dev` | `astro-site`: as the deploy stage's |
| `package-name` | from `pyproject.toml` or `package.json` | Libraries: the registry name |
| `npm-registry` | `https://registry.npmjs.org` | `npm-library`: where `release` publishes |

| Secret | Meaning |
|---|---|
| `cloudflare-api-token` | `astro-site`: the deploy stage's Cloudflare token will do |
| `discord-webhook-url` | The errors channel's webhook: `DISCORD_WEBHOOK_URL_ERRORS` |

The calling job grants `contents: read`, `statuses: write` (the record),
`packages: read` (the GHCR deploy record) and `id-token: write` (the Lambda's
OIDC role), whatever its profile. In `pipeline.yml`:

```yaml
  verify:
    needs: [build, release, deploy]
    if: always() && needs.deploy.result == 'success'
    permissions:
      contents: read
      statuses: write
      packages: read
      id-token: write
    uses: $/.github/workflows/stages-verify.yml
    with:
      profile: ${{ inputs.profile }}
      environment: ${{ github.ref == 'refs/heads/main' && 'production' || 'development' }}
      version: ${{ needs.deploy.outputs.deployed-version || needs.release.outputs.version }}
      build-version: ${{ needs.build.outputs.version }}
      sha: ${{ github.ref == 'refs/heads/main' && needs.release.outputs.sha || github.sha }}
      artifact-name: ${{ needs.build.outputs.artifact-name }}
      artifact-digest: ${{ needs.build.outputs.artifact-digest }}
      url: ${{ github.ref == 'refs/heads/main' && inputs.url || (github.ref != 'refs/heads/main' && inputs.url-development) || '' }}
      # and the repository's target inputs, as for deploy
    secrets:
      cloudflare-api-token: ${{ secrets.CLOUDFLARE_PAGES_API_TOKEN }}
      discord-webhook-url: ${{ secrets.DISCORD_WEBHOOK_URL_ERRORS }}
```

`evaluate-post` needs `verify` and runs only when it reports `verified`
`true` (or `skipped`); see Evaluation stages.

### Release-check stage

`verify` shows that development runs this build; `release-check` shows that
the build works there. It is a python-service stage, run on a push to dev
after `verify` passes, for a repository that passes `release-check-commands`
and has a development function (`lambda-function-name-development`, or
`function-name-development` in `lambda-functions`). Any other repository
skips it.

The stage (`stages-release-check.yml`) checks out the commit, sets up the
fleet's uv and Python, assumes `release-check-role-arn` when one is given,
and runs the commands with `RELEASE_CHECK_ENVIRONMENT` (development),
`RELEASE_CHECK_FUNCTION_NAME`, `RELEASE_CHECK_FUNCTIONS` and `AWS_REGION` in
their environment. What the commands do is the repository's own. The
fleet's rule (infra README, "Development environment for a cog") is that they
invoke the development function on checked-in fixtures, touch no production
data, make one real external call on the success path, and leave negative
paths to mocked tests.

It reports and never blocks. A failure fails the job, so the dev push run
and the promotion pull request's checks show it, and the Discord errors
channel is told. No ruleset requires the job and nothing after it waits on
it, so the promotion can still merge. The result is also written as the
commit status `pipeline/release-check (development)`.

```yaml
    uses: mini-app-polis/.github/.github/workflows/pipeline.yml@v4
    with:
      profile: python-service
      # ...
      lambda-function-name-development: ${{ vars.AWS_FUNCTION_NAME_DEVELOPMENT }}
      release-check-role-arn: ${{ vars.AWS_RELEASE_CHECK_ROLE_ARN }}
      release-check-commands: uv run pytest tests/release_check
```

The self-test runs the stage with `target: fake`: once with commands that
pass and check the environment they are given, and once with commands that
fail, which must be read as failed.

### Publishing a Python library

A `python-library` is deployed by publishing its release to PyPI, and that
one step cannot be a job of `pipeline.yml`. PyPI publishes by trusted
publishing: a publisher on PyPI names the repository, the workflow file and
the environment, and PyPI checks the workflow against the OIDC token's
`job_workflow_ref`, the file that defines the job. A job in `pipeline.yml`
is defined in this repository, so PyPI refuses it, whatever the caller. So
the library's `ci.yml` has a `publish` job after `pipeline`, and the
`pypi-publish` action is everything it does; a `commons-update` job after
it re-locks the fleet onto the release (see commons-update):

```yaml
  publish:
    needs: pipeline
    if: needs.pipeline.outputs.published == 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 30
    environment: production
    concurrency:
      group: publish-${{ github.repository }}
      cancel-in-progress: false
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: mini-app-polis/.github/.github/actions/pypi-publish@v4
        with:
          artifact-name: ${{ needs.pipeline.outputs.artifact-name }}
          artifact-digest: ${{ needs.pipeline.outputs.artifact-digest }}
          version: ${{ needs.pipeline.outputs.version }}

  commons-update:
    needs: [pipeline, publish]
    permissions:
      contents: read
    uses: mini-app-polis/.github/.github/workflows/commons-update.yml@v4
    with:
      package: miniapppolis-common-utils
      version: ${{ needs.pipeline.outputs.version }}
    secrets: inherit
```

It runs on `main` once `release` has published, in the same run. The
action:

1. asks PyPI, with the job's OIDC token, whether it would accept a publish
   from this job, and fails with PyPI's reason if not, before anything is
   sent;
2. takes the build's artifact from the run by digest, and refuses it
   unless `dist/` holds one wheel and one sdist of the release's version
   (the build wrote the release's version, see Build stage, "Version");
3. reads what PyPI has of the release. When PyPI has these files with
   these bytes, nothing is sent; when it has some of them (a publish that
   stopped partway), the rest are sent; when it has the version with other
   bytes, the job fails, since PyPI never replaces a file and the release
   cannot be published again;
4. publishes with `uv publish --trusted-publishing always` and the
   fleet's uv, skipping any file PyPI already has;
5. waits until PyPI serves the release with these files (its CDN can lag
   the upload by minutes), which is this profile's verify;
6. stops there: the `commons-update` job after it re-locks the fleet onto
   the release, in the same run, once PyPI serves it.

Re-running the job is safe at every step. The decisions are `pypi.sh`
beside the action, which `scripts/test-pypi-publish.sh` proves against a
stand-in PyPI. With `mode: check` the action makes only the token
exchange: a job the pipeline needs can run it on `main` so a publisher
that does not match stops the run before a version number is spent.

**On PyPI**, each package's trusted publisher is the repository, the
workflow `ci.yml` and the environment `production` (or no environment).
The repository needs the `production` environment, with `main` as its only
deployment branch, as every repository on the pipeline has. The library's
`.releaserc.json` then neither builds nor publishes: no `publishCmd`, and
no `verifyConditionsCmd` that exchanges a token, since `release` runs in
`pipeline.yml`, which PyPI does not trust.

### Testing a library change before it is released

A change to one of the fleet's libraries (common-python-utils, identity) can
be used from a consumer's `dev` as soon as it is on the library's `dev`,
with no release in between. The consumer takes the library from git on its
`dev`, in `pyproject.toml`:

```toml
[tool.uv.sources]
miniapppolis-common-utils = { git = "https://github.com/mini-app-polis/common-python-utils", branch = "dev" }
```

then `uv lock` (and `uv lock --upgrade-package miniapppolis-common-utils`
for each later library commit). The consumer's dependency, extras and range
stay as they are: uv takes the git source in place of PyPI and does not hold
it to the range. Once the library is released, the entry comes out and
`uv lock` goes back to PyPI.

python-checks refuses a `uv.lock` that takes a `miniapppolis-*` package from
git on `main` or on a pull request into `main` (`dev-source-guard.sh`,
proved by `scripts/test-dev-source-guard.sh`), so an entry left in stops the
promote pull request rather than shipping an unreleased library. While the
entry is in, commons-update leaves that consumer alone: its lock does not
take the library from PyPI.

### Evaluation stages

`stages-evaluate.yml` is every evaluation stage, chosen by `phase`. Each asks
api-kaianolevine-com (`POST /v1/evaluations/runs`) for a deterministic
conformance evaluation of one commit, pinned by its full `sha`, and records
the phase on every finding.

- **`evaluate-pr`** (`phase: pull-request`) runs on the
  promote pull request, on its own (the pull request's run has no stages
  or build of its own, see Stage graph), the one `promote.yml` keeps open from `dev` into
  `main`, each time it is opened or updated, on its head commit
  (`github.event.pull_request.head.sha`). It waits and decides as
  `evaluate-pre` does, and its job is a check on the pull request: it fails
  on a `CRITICAL` or `ERROR` finding, naming the findings in its error and
  listing every one in its summary, so what would stop the release is known
  while the pull request is open, before the merge runs `evaluate-pre`. It
  gates nothing itself: `evaluate-pre` still gates the release. The API
  keeps a pull-request evaluation's findings out of the repository's
  current findings and Pipeline Health, which describe `main`; they are
  read only through the outcome. Pull requests into `dev` (commons-update,
  dependency fixes, agent work) and from another repository skip it, and
  so does `terraform-infra`, which cuts no release and has no
  `evaluate-pre`.

- **`evaluate-pre`** (`phase: pre-release`) runs on a push to `main`
  beside the stages and `build`, on the commit about to be released, and
  gates `release`. It waits
  for the outcome and passes only when the evaluation is complete and holds
  no blocking finding. It fails as soon as a blocking finding arrives, and
  it fails when no decision comes within `evaluate-timeout-seconds` (fail
  closed): a release goes out only on an evaluation that said yes, except
  for the repositories the evaluation itself runs on (below).
- **`evaluate-post`** (`phase: post-release`) runs after `verify`, on the
  release `release` published in the same run: its `version`, `tag` and
  `sha` come in as inputs from `release`'s outputs, never from another run.
  It asks and reports; it does not wait for the findings and fails only when
  the API does not accept the request, since a dropped request leaves the
  release unevaluated while looking fine. When `published` is anything but
  `true` there is no release, and it skips and says so without asking.

**What blocks a release.** A `CRITICAL` or `ERROR` finding. ecosystem-standards'
`index.yaml` defines `ERROR` as a violation that "requires remediation before
next deploy", which is exactly the decision this stage makes; `CRITICAL` is
emitted when the evaluation itself could not run, which is no evaluation at
all. The evaluator also reports a repository it could not read (its
download failed, or processing raised) as an `ERROR` status row, so that
blocks too. `WARN` ("remediation recommended") and `INFO` are reported in
the job summary and do not block. Severities are what the evaluator posts,
after the repository's exemptions, deferrals and downgrades in its
`evaluator.yaml`, so a rule is waived for a repository there, not here.

**When there is no answer.** `release_without_answer` in `pipeline.yaml`
lists the repositories the evaluation cannot run without. If one of them is
broken in production there is no evaluation, so its own fix could never be
released. For those alone, `evaluate-pre` lets the release go on when the API
cannot be reached or is failing (5xx), or when no decision comes in time.
The run's summary says the release went out without an evaluation, and the
Discord errors channel is told. A blocking finding still stops them, and so
does a request the API refused (4xx), which is an answer. Every other
repository fails closed. `evaluate-pr` makes no exception: it gates nothing,
so it stays red to show there was no evaluation.

**How it waits.** The request is answered before anything is evaluated, so
`evaluate-pre` and `evaluate-pr` read `GET /v1/evaluations/runs/outcome?repo=&sha=&phase=&since=`
with backoff (from `poll-initial-seconds`, doubling, capped at
`poll-max-seconds`). The API answers with the newest evaluation of that
commit and phase that started at or after `since` (the moment the stage
asked): its state (`pending`, `running` or `complete`), its findings counted
by severity, and the findings themselves. Findings are only ever added to a
run, so a blocking one decides at once, finished or not. A pass needs
`complete`: an evaluation holding its `SUCCESS` row (a clean one), or one
whose findings stopped arriving the API's settle period ago. The evaluator
computes every check, then posts a repository's findings together, so a
quiet run has finished. An API without the outcome route (404) fails at once, as `unsupported`.
The decisions are `evaluate-decision.sh` in the `evaluate-decision` action;
`scripts/test-evaluate-decision.sh` proves them against `stand-in.py`, a
stand-in for the two API routes.

**Running it twice.** A re-run asks again. The API has no request-level
idempotency today: a repeated (repo, sha, phase) is enqueued as a second
evaluation under its own run id, and its findings are deduplicated only
within that run. The stage tolerates that: it reads only evaluations that
started after its own request, and of those the newest, so a re-run decides
on the evaluation it asked for, never on a stale one (a transient
"could not download" row included). Pipeline Health shows each repository's
newest run, so the second evaluation replaces the first there.

**The key.** `secrets.api-key` is the `ci-validator` machine key, the
organisation secret `CI_VALIDATOR_API_KEY`, as for `evaluate.yml`. It holds
one scope, `evaluations.runs.create`: it can cause an evaluation, not write a
finding. A cog's key is never passed here. Reading the outcome needs no key:
like `GET /v1/evaluations`, it is public and read-only.

| Input | Default | Meaning |
|---|---|---|
| `phase` | required | `pre-release`, `post-release` or `pull-request` |
| `sha` | required | The full commit sha: `github.sha` before release, `release`'s `sha` after, the pull request's head commit for `pull-request` |
| `version`, `tag` | empty | `post-release`: `release`'s `version` (required when published) and `tag` (empty: `v<version>`) |
| `published` | empty | `post-release`: `release`'s `published`; anything but `true` skips |
| `repo`, `org` | the calling repository | What to evaluate |
| `api-url` | `https://api.kaianolevine.com` | Base URL of api-kaianolevine-com |
| `timeout-minutes` | `10` | How long the job may run |
| `evaluate-timeout-seconds` | `300` | `pre-release` and `pull-request`: how long to wait for a decision before failing closed. A deterministic evaluation finishes within a minute of being picked up |
| `poll-initial-seconds`, `poll-max-seconds` | `5`, `20` | `pre-release` and `pull-request`: the backoff between reads |
| `target` | `live` | `fake` is the self-test's stand-in. Consumers leave it, and `fake-scenario` and `expect-failure`, which only it takes |

| Output | Meaning |
|---|---|
| `result` | `pre-release` and `pull-request`: `pass`, `blocked`, `timeout`, `unsupported` or `not-requested`. `post-release`: `requested`, `not-requested` or `skipped` |
| `requested` | `true` when the API accepted a request from this run |
| `exception` | `pre-release`: `true` when there was no answer and the release goes on without one |
| `announced` | `true` when that was posted to the errors channel |
| `message-id` | The queue message the request became: the evaluation's id until it has a run |
| `run-id` | `pre-release` and `pull-request`: the run the outcome was read from, which its findings are filed under |

No evaluation job uses the run's token, so each is called with
`permissions: {}`. In `pipeline.yml`:

```yaml
  evaluate-pr:
    needs: build
    if: >-
      github.event_name == 'pull_request' &&
      github.event.pull_request.base.ref == 'main' && github.event.pull_request.head.ref == 'dev' &&
      github.event.pull_request.head.repo.full_name == github.repository && inputs.profile != 'terraform-infra'
    permissions: {}
    uses: $/.github/workflows/stages-evaluate.yml
    with:
      phase: pull-request
      sha: ${{ github.event.pull_request.head.sha }}
    secrets:
      api-key: ${{ secrets.CI_VALIDATOR_API_KEY }}

  evaluate-pre:
    needs: [build]
    if: github.ref == 'refs/heads/main' && github.event_name == 'push'
    permissions: {}
    uses: $/.github/workflows/stages-evaluate.yml
    with:
      phase: pre-release
      sha: ${{ github.sha }}
    secrets:
      api-key: ${{ secrets.CI_VALIDATOR_API_KEY }}
      discord-webhook-url: ${{ secrets.DISCORD_WEBHOOK_URL_ERRORS }}

  release:
    needs: [evaluate-pre]
    # ...

  evaluate-post:
    needs: [release, verify]
    # Skipped with its reason when nothing was published; otherwise only
    # after verify passed.
    if: always() && needs.release.result == 'success' && (needs.release.outputs.published != 'true' || needs.verify.result == 'success')
    permissions: {}
    uses: $/.github/workflows/stages-evaluate.yml
    with:
      phase: post-release
      published: ${{ needs.release.outputs.published }}
      version: ${{ needs.release.outputs.version }}
      tag: ${{ needs.release.outputs.tag }}
      sha: ${{ needs.release.outputs.sha }}
    secrets:
      api-key: ${{ secrets.CI_VALIDATOR_API_KEY }}
```

**From `evaluate.yml`.** The fleet's `ci.yml` `evaluate` jobs keep calling
`evaluate.yml@v4`, which is unchanged: it asks for an evaluation of `main`
and does not wait, and its callers need do nothing. A repository moves to
the evaluation stages when it moves onto `pipeline.yml`, in the same change
that drops its own `evaluate` job: `evaluate-pre` and `evaluate-post` replace
it, and nothing else in its caller changes. `evaluate.yml` stays for
`scope: fleet` (ecosystem-standards and evaluator-cog) and for
`evaluate-now.yml`.

### Enforced and subscribed

Two layers keep the pipeline whole.

- **Enforced.** infra's organization ruleset `pipeline-main` requires a
  pull request into the default branch of every repository in
  `pipeline.yaml`'s `on_pipeline`, and requires `required.yml` from this
  repository, at the current major's tag, to pass on it. `required.yml`
  runs `security.yml`'s secret scan, dependency audit and static analysis
  in the target repository; the repository does not own that copy and
  cannot remove or edit it. The SBOM is a build artifact, made by the
  pipeline's own `security` stage, not a gate. The promote App is the
  ruleset's one bypass, for the release's commit.

  GitHub runs ruleset workflows only on pull request and merge-queue
  events, never on pushes, so `dev`, which takes direct pushes and
  auto-merges, is not held by the ruleset: every change reaches the
  default branch through the promotion pull request, where it is checked
  once. The deterministic conformance check is not a merge check: it is
  `evaluate-pre`, which gates the release on a push to `main` (see
  Evaluation stages).
- **Subscribed.** Everything else in the stage graph reaches a repository
  through its caller at the current major. Conformance rules require the
  caller to be thin, at the current major, with no inline jobs beyond the
  extension points and no deploy path outside the pipeline.

### The event deploy freeze

A deploy restarts an app its users may be in the middle of using at an event.
So the repositories `pipeline.yaml`'s `deploy_freeze` lists are under a freeze
from the day before an event until it is over: a pull request into `main` that
is opened or pushed to in that time cannot merge.

- **The days.** From the day before the event's start date through its end
  date, whole days in the event's own timezone. An event from 31 December to
  3 January holds merges from 30 December through 3 January, and they are
  open again on 4 January. Dates come from the public list,
  `GET https://api.deejaytools.com/v1/events`, and every event on it counts.
- **What holds the merge.** The `deploy freeze` job fails, and the ruleset
  blocks the merge until it passes. `deploy-freeze.yml` holds the job, and the
  ruleset's required workflow, `required.yml`, calls it. Its error
  names the event and the day merges open.
- **When it runs.** GitHub runs a ruleset workflow only when a pull request is
  opened, reopened or pushed to; a label or a new day does not start it. So a
  pull request that went green before the freeze began stays green, and
  nothing stops its merge. A held one stays red after the event until its
  failed `deploy freeze` job is re-run, which reads the date and the labels
  afresh.
- **Overriding it.** Add the label `deploy-freeze-override` to the pull
  request, a hotfix's promotion included, then re-run the failed `deploy
  freeze` job. The label covers that pull request alone, later pushes to it
  included. The check's summary and a notice say which event was overridden,
  who added the label and when, and the pull request's own timeline keeps the
  label for good.
- **Dates that cannot be read.** The check warns and passes. One event with a
  bad date or timezone is warned about and not counted, and the others still
  are.

The label has to exist in each repository before it can be picked:

```bash
for repo in $(python3 .github/actions/deploy-freeze/deploy-freeze.py repos); do
  gh label create deploy-freeze-override --repo "mini-app-polis/$repo" \
    --color B60205 --description "Merge to main during an event's deploy freeze"
done
```

The logic is `.github/actions/deploy-freeze/deploy-freeze.py`; `deploy freeze
check` in the self-test runs `scripts/test_deploy_freeze.py`.

### Finishing a stopped release

A release that stopped partway is finished inside the pipeline, never by
hand, and never blocks the releases after it:

- **Stopped in `release`** (its release commit pushed, its tag, GitHub
  release or major tag not): the next release on `main` finishes it first,
  then cuts its own (see Shared release, "Re-running a release"). Re-running
  the stopped run finishes it sooner.
- **Stopped in `deploy`, `verify` or `evaluate-post`:** the next release
  deploys, verifies and evaluates a newer version, which supersedes it.
  Re-running the stopped run's failed jobs finishes it sooner.

The pipeline-main-failing-streak alarm and Pipeline Health show a stopped
release; the steps are in the Pipeline runbook, "A release that stopped
partway". `release.yml` and the action also take `ref`, a release tag on
`main`, to finish that release in a run of its own.

### Changing the pipeline

The pipeline changes on this repository's `dev` branch and reaches `main`
through the promotion pull request. Every push to `dev` and every pull
request runs workflow static analysis and the pipeline against one fixture
repository per profile (see Testing the pipeline below). A failing fixture
blocks the release. Callers pin a tag cut from `main`, so nothing on `dev`
reaches them before it is released.

- **Protection.** `main` takes a change only by pull request, with this
  repository's security checks and the self-test's gate passing
  (`pipeline / stages / security / …` and `pipeline / self-test / gate`):
  the `main` ruleset, declared in infra. No review is required, since the organisation has one member who
  cannot approve their own pull request. `CODEOWNERS` names the owner of
  the workflow and action paths and `pipeline.yaml`. The release pushes
  its version commit and moves the major tag as the promote App, the
  ruleset's one bypass: GitHub does not accept GitHub Actions itself as a
  bypass actor.
- **Releases.** This repository releases with semantic-release on every
  merge to `main` that has a releasable commit, as every other repository
  does (see Versioning below).

- **Canary first.** A new major runs on the canary repositories named in
  `pipeline.yaml` first, one for each deploy target. It moves to the rest of the fleet after the soak
  period in `pipeline.yaml` has passed with every stage exercised on `dev`
  and `main`, including one recovery of a stopped release, and no failure caused by
  the pipeline.
- **Versions.** semantic-release cuts `vX.Y.Z` from the commit messages and
  moves the major tag (see Versioning below). Callers pin the major. A
  breaking change ships only in a new major; the previous major keeps
  working through a deprecation window that ends when the whole fleet has
  moved.
- **Rollback.** Revert the change on `dev` and release it: the release
  moves the major tag onto the reverted pipeline, and callers pick it up
  on their next run with no change of their own (see Pipeline runbook,
  "Rolling back a bad pipeline version").

#### Moving a repository's deploys onto the pipeline

Until a repository is on the pipeline, its platform deploys it from a
branch as today. Every switch below defaults to that, so nothing changes
until a repository opts in, and a repository's auto-deploy goes off in the
same change that moves its deploys onto the pipeline: the canaries in
`pipeline.yaml` first, then the rest after their soak. For one repository:

1. **Environment and secrets.** In the repository, a `production`
   environment, with `main` as its only deployment branch and any
   protection rules wanted, and the target's secrets: `RAILWAY_TOKEN` and
   `RAILWAY_TOKEN_DEVELOPMENT` for a Railway service,
   `CLOUDFLARE_PAGES_API_TOKEN` for a Pages site, and for a Lambda the
   deploy role it already has.
2. **The caller.** Its `ci.yml` calls the pipeline with its profile and its
   target inputs (`railway-service`; `pages-project` and
   `cloudflare-account-id`; or the Lambda's), and drops its own deploy jobs.
   `pipeline.yaml` lists it in `on_pipeline` in the same change. Its
   release then pushes as the promote App (`secrets: inherit` passes the
   org's `PROMOTE_APP_CLIENT_ID` and `PROMOTE_APP_PRIVATE_KEY`), and its
   `.releaserc.json` turns off `@semantic-release/github`'s
   `successComment`, `failComment` and `releasedLabels`, which need Issues
   access the App does not have. Once this lands on `main`, an infra apply
   puts the repository under the organization ruleset (see Enforced and
   subscribed).
3. **Branch auto-deploy off, in IaC.**
   - *Railway*: in `.railway/railway.ts`, the service's `github()`
     source goes, leaving it with none: a service with no source has no
     branch to deploy from, and changes only when the deploy stage uploads
     to it. Its `build` settings stay (the Dockerfile builder), since
     Railway builds what is uploaded. Development, which `railway.ts` does
     not manage yet (Railway refuses a development-scoped plan), has its
     source disconnected once on its dashboard, recorded in the pull
     request.
   - *Cloudflare Pages*: in mini-app-polis/infra, set the project's
     `git_deployments = false` (see that repository's README, "Turning a
     Pages project's Git builds off"). Its Git connection, domains and
     variables stay; only the builds on push stop.
   - *Lambda*: nothing to turn off. The cogs already deploy from CI, not
     from a branch.
4. **Order.** Merge the IaC changes before the caller change reaches
   `main`. If the caller lands first, a release is deployed twice, by the
   platform and by the pipeline: harmless, but not one deploy. After that a
   push to `dev` deploys development from the pipeline, and the next
   release deploys production behind `production`.
5. **Back out.** Revert the caller and the IaC changes; the platform deploys
   from the branch again.

### Testing the pipeline

`ci.yml` calls this repository's own `pipeline.yml` with the
`shared-workflows` profile, whose `self-test` job calls `self-test.yml` on
every pull request and every push. `release` needs `self-test`, so anything
that fails there blocks the release. Every other profile skips the job; it
and the workflows it calls name each other with `$/`, since a fleet
caller's run resolves them too, and there `./` would name the caller. Nothing in it is path-filtered: a required check that never
reports holds a pull request open for good.

- **Static analysis.** `workflow-checks.yml` runs actionlint (with a pinned
  shellcheck), zizmor and `scripts/check-workflow-timeouts.py` over
  `.github`. Each tool is pinned to one release and checked against its
  SHA-256 before it runs. zizmor runs offline and fails on any
  high-severity finding; the medium and low findings already present are
  printed and do not fail. actionlint fails on any error. The places it
  misreads, and why, are in `.github/actionlint.yaml`; shellcheck's style
  notes are left out.
- **Fixtures.** `fixtures/<profile>/` holds one minimal repository per
  profile in the Profiles table, with only what that profile's existing
  stages need to run green. The `stages` job runs `stages-test.yml`
  against each: every stage before `build`, ending in its `test` gate,
  with the stages the profile has nothing for skipped in sight. Between
  them the fixtures take every branch a stage has: `api-service` has an
  integration test that needs the Postgres service container and fails
  without it, `npm-library` has `lint` and `test` scripts and `astro-site`
  has neither but has a Pages Function, `python-service` and
  `python-library` have no integration tests. The `build` job runs `stages-build.yml` twice against each fixture
  and takes the artifact by digest with `fetch-artifact`
  (`self-test-build.yml`), and `artifact-digest check` runs
  `scripts/test-artifact-digest.sh`, which plants a digest mismatch and
  every other way an artifact can be wrong. The same `build` job then runs
  `stages-deploy.yml` against the fixture's stand-in target, to development
  and to production, twice each, and `deploy decision check` runs
  `scripts/test-deploy-decision.sh`. Then it runs `stages-verify.yml`
  against a stand-in service serving what the deploy stand-in recorded: it
  must verify in each environment, twice in production, and, with the
  stand-in serving another version, time out, fail its job, post to the
  stand-in Discord and record the release as not verified. `verify decision
  check` runs `scripts/test-verify-decision.sh`. `pypi publish check` runs
  `scripts/test-pypi-publish.sh` and `scripts/test-dev-source-guard.sh`. `pages functions check` runs
  `scripts/test-pages-functions.sh`, `lambda functions check` runs
  `scripts/test-lambda-functions.sh`, `several functions check` builds
  `fixtures/python-service-multi` with two functions and requires one zip
  serving both, and `static site check` builds
  `fixtures/astro-site-static`, an astro-site with no Functions, and
  requires its artifact to be the built site alone. `release version check`
  runs `scripts/test-release-version.sh`. The `fixture` job runs the release stage twice on one commit,
  re-runs it after each way it can stop partway, and, for the Python fixtures, the local `python-checks` action with
  every check in one job as `python-test.yml` runs it (not
  `python-test.yml` itself, which runs the published action and so would
  test what is already released). The `shared-workflows` fixture also
  runs the static analysis above on its own workflows. The evaluate jobs
  run `stages-evaluate.yml` against a stand-in API once, not per fixture,
  since an evaluation asks about a commit rather than a profile's build:
  `evaluate-pre` must pass a clean evaluation, pass again when re-run on the
  same commit, and fail (its release would not run) on an `ERROR` and on an
  evaluation that never finishes; `evaluate-pr` must pass a clean evaluation
  and fail on an `ERROR`; `evaluate-post` must ask for a release
  wired from release outputs, and skip without asking when nothing was
  published. `evaluate decision check` runs
  `scripts/test-evaluate-decision.sh`. `plan` runs against the
  `terraform-infra` fixture for real, since it declares no provider and no
  backend: a plan of it needs no credential and changes nothing. Every stage in the stage graph now
  runs against the fixtures, so there is no `not run yet` job; a stage
  added before it can run here brings one back.
- **No side effects.** A fixture never publishes a package, tags a fleet
  repository, deploys or posts an evaluation. The release stage runs only
  as a dry run, in a scratch repository whose one remote is a bare
  repository beside it, with a `.releaserc.json` that lists no publishing
  plugin. Python fixtures carry the `Private :: Do Not Upload` classifier
  and Node fixtures are `private`, so a registry refuses them even if
  something tried. No fixture names the shared contract suite, so `contract`
  calls the development API against none of them; the `terraform-infra`
  fixture names a repository suite that takes no key and whose commands
  reach no API, so a fixture still needs no secret and reaches no network
  beyond package and container registries.
  The build stage uploads only to the run, and the `api-service` image is
  saved to a tarball, never pushed. The deploy stage runs with
  `target: fake`: it takes the artifact by digest and makes every decision a
  live deploy makes, but its target is a record kept in the run as an
  artifact, so it reads and changes nothing outside the run and needs no
  secret. The verify stage runs with `target: fake` too: it polls a
  stand-in service on the job's own loopback, posts its alarm there, and
  keeps its record as an artifact of the run instead of a commit status.
  The evaluation stages run with `target: fake`: the API they ask is a
  stand-in on the job's loopback with a key of its own, so they read no
  secret and post no evaluation.
- **One gate.** The `gate` job in `self-test.yml` passes only if every
  other job there passed. It is the check `main` requires, and its name
  does not change as fixtures or stages are added.

`stages-test.yml`, `security.yml`, `workflow-checks.yml` and the
`python-checks` action take a `working-directory` input for this: the directory, inside the checkout,
holding the repository to check. Consumers leave it at its default, the
checkout itself.

#### Running a stage twice

Every stage contract above says why a second run on the same commit
changes nothing. Today the fixtures prove it for `release`:
`scripts/check-release-rerun.sh` runs the release on a fixture's
unreleased commit and sees the version it would cut, records that release
as a tag, runs the release again on the same commit, and fails unless the
second run finds nothing to release and the remote still holds one tag.
The first run is what keeps the second from passing vacuously; alongside
each run, the action's `release-state.sh` must say `release` on the
unreleased commit and `finish` with that tag on the released one.
`scripts/check-release-resume.sh` proves the re-run of a release that
stopped partway, in the same kind of scratch repository: a release commit
pushed with no tag (and a later release finishing it itself), a tag
with no GitHub release, a major tag never moved, an older release finished
without dragging the major tag back, and the reconciler's `ref`, from any
branch, as a release tag on `main` only. Each re-run must leave exactly one
tag and one release commit per version, and a second re-run must change
nothing. The GitHub release is made through the API, which cannot run
there, so the proof stops at `release-state.sh` asking for it. `lint`,
`unit` and `integration` change nothing outside the run, so running them
twice is safe by construction. `contract` writes only fixed rows that the
development API upserts; it is not run twice here because no fixture may
reach that API.

As each later stage lands it adds its own proof here, run twice against
the fixtures in the same job:

- `build` reuses the artifact already in the run for this commit, and the
  second run reports the same digest. The `build` job in `self-test.yml`
  proves it for every fixture.
- `deploy` reads what the target runs first; against a fixture its target
  is a stand-in that only records, and the second run must skip with the
  version already there. The `build` job in `self-test.yml` proves it for
  every fixture and both environments; a profile with nothing to deploy
  must report nothing deployed.
- `verify` only reads, so it needs no more than to pass twice. The `build`
  job in `self-test.yml` runs it twice in production for every fixture,
  after a run to development, and then once against a version that is not
  the release, which must fail.
- `evaluate-pre` and `evaluate-post` only ask and read. A re-run asks
  again and decides on the evaluation it asked for (see Evaluation stages);
  the `evaluate-pre-again` job in `self-test.yml` runs it a second time on
  the same commit, which must pass again. Once the API answers a repeated
  (repo, sha, phase) with the evaluation it already has, the same job
  proves that, with no change to the stage.

#### Pointing it at pipeline.yml

The self-test calls the stage workflows one by one, not `pipeline.yml`.
`pipeline.yml` itself is checked by the static analysis, and its wiring is
what a canary's runs exercise. For the `stages`, `build`, `fixture` and
evaluate jobs in `self-test.yml` to become one matrix job over the profiles
that calls it:

```yaml
  fixture:
    name: fixture (${{ matrix.profile }})
    strategy:
      fail-fast: false
      matrix:
        profile: [python-service, api-service, railway-cron, python-library, astro-site, npm-library, catalog, terraform-infra, shared-workflows]
    uses: ./.github/workflows/pipeline.yml
    with:
      profile: ${{ matrix.profile }}
      working-directory: fixtures/${{ matrix.profile }}
```

`pipeline.yml` needs a `working-directory` input that every stage honours,
as `stages-test.yml` does, and every stage that reaches outside the run
needs a mode the fixtures run it in that has no effect outside the run:
deploy, verify and evaluate have one, `target: fake`, and `release` has
none (its proofs run in scratch repositories, outside the workflow). The
matrix job would also share the run with the stage jobs' fixed artifact
names (each commit's build, each stand-in's record), so it replaces them
rather than running beside them. A stage the profile
has no use for is skipped with its reason, as the stages before `build`
already are. `gate` keeps its name and needs the new job.
A new profile adds a directory under `fixtures/` and an entry in the
matrix.

## Pipeline runbook

What to do when the pipeline, or something it shipped, goes wrong. Every
procedure here stays inside the pipeline: it re-runs a run, or lands a
change that the pipeline releases and deploys. None of them builds,
tags, publishes or deploys from a workstation or a platform's dashboard.

Three facts about GitHub's re-runs carry every procedure below:

- **A re-run is the same run.** It keeps the run's commit (`GITHUB_SHA`),
  its ref and its earlier jobs' outputs and artifacts, so a re-run deploy
  takes the artifact `build` made, by digest, and a production re-run
  still runs on `main`, which the deploy stage's guard requires.
- **"Re-run failed jobs" and "Re-run job" keep the pipeline's version.**
  They run the reusable workflows from the commit the first attempt
  resolved the caller's tag to. "Re-run all jobs" resolves the tag again,
  so it picks up whatever the major tag points at now.
- **A run can be re-run for 30 days after it started**, and only while
  the artifacts it needs are still kept (the repository's artifact
  retention). After that, a new run is the only way back in.

From the Actions tab, a run's "Re-run jobs" menu holds "Re-run failed
jobs" and "Re-run all jobs", and each job in the run's graph has its own
re-run button, which re-runs that job and every job that needs it. The
same from a terminal: `gh run rerun <run-id> --failed` and
`gh run rerun --job <job-id>`.

What a release and a deploy leave behind, which every procedure ends by
checking:

| Record | Where | Written by |
|---|---|---|
| The release tag `vX.Y.Z` | on the release commit, `chore(release): X.Y.Z [skip ci]` (or `[skip actions]`) | `release` |
| The GitHub release | the repository's Releases | `release` |
| The major tag `vN` | in a repository that keeps major tags, on the newest release of that major | `release` (`move-major-tag.sh`) |
| What production runs | Railway: the GHCR tag `production-deployed`. Lambda: the function's CodeSha256. Pages: the served deployment's `pipeline-deploy version=… artifact=…` message | `deploy` |
| The verify record | commit status `pipeline/verify (production)` on the release commit | `verify` |
| The post-release evaluation | Pipeline Health, for that version | `evaluate-post` |

### A CI platform outage

When GitHub Actions is down or degraded (githubstatus.com says so, or
jobs sit queued, fail to start, or fail in setup with no change of
yours), the pipeline pauses. Nothing it deploys stops: every target keeps
running what it ran, because once a repository is on the pipeline
nothing else changes what runs.

| What | During the outage |
|---|---|
| Runs on `dev` | Do not start, sit queued, or fail partway. Development is not deployed |
| Pull requests | Get no checks, so `automerge.yml` merges nothing into `dev` |
| The promotion pull request | `promote.yml` does not update it, and `required.yml` cannot run on it, so the organization ruleset holds it unmerged |
| A release in progress on `main` | May stop at any stage. Its run is in one of the states in "A release that stopped partway" below |
| Deploys | None to either environment |
| Fleet jobs | `commons-update.yml`, `dependency-fix.yml`, `agent.yml` and evaluation passes do not run |

**Resuming.** Once Actions is healthy:

1. Let queued runs start on their own. A run that starts late runs
   normally; cancelling it gains nothing.
2. Find the runs the outage stopped: in each repository's Actions tab,
   the runs of CI that failed or were cancelled during the outage.
3. Re-run each one with **Re-run failed jobs**, oldest first, `main`
   before `dev`. That re-runs the failed and cancelled jobs and every job
   after them, in the original run, at the pipeline version it started
   with. Every stage is safe to run twice (see Stage contracts): `build`
   reuses its artifact, `release` finishes a release already cut instead
   of cutting another, and `deploy` skips a target that already runs the
   version.
4. A run on `main` that reached `release` is a release in progress: carry
   on with "A release that stopped partway" below until its records are
   complete.
5. A push the outage dropped altogether has no run to re-run. Its
   changes go out with the next push to that branch: `release` releases
   every commit since the last tag, and `deploy` deploys the newest
   build.

**Never by hand,** during an outage or after it:

- No deploy from a workstation or a dashboard (`railway up`, Railway's
  redeploy or rollback, `wrangler pages deploy`, Pages' rollback,
  `aws lambda update-function-code`), and no turning a platform's branch
  auto-deploy back on. The deploy stage reads its own record of what a
  target runs (the table above); a hand deploy leaves that record wrong,
  so the next run skips a deploy it needed, or `verify` fails on a target
  it cannot account for.
- No tag, GitHub release, major-tag move or package publish by hand.
  `release-state.sh` finds a release by its tag and release commit; a tag
  pushed by hand on the wrong commit stops every later release with "Two
  commits claim one version".
- No bypassing the ruleset to merge the promotion pull request. It waits
  for `required.yml`, which runs once Actions is back.
- No **Re-run all jobs** on a run the outage stopped. It asks for a
  second pre-release evaluation and resolves the pipeline's tag again,
  which may run a newer pipeline than the run started with.
- No cancelling a `release` or `deploy` job that is running. Their
  concurrency groups never cancel one partway, and neither should a
  person.

### A release that stopped partway

A release on `main` can stop after any of its steps: in `release` itself
(after the release commit, after the tag, after the GitHub release), or
in a later stage (`deploy`, `verify`, `evaluate-post`). The next release
finishes or supersedes it (see Finishing a stopped release); to finish it
sooner, a person asks the original run to go on, by these steps.

**Recognising one.** The run on `main` is red at `release` or after it,
or a later release's `release` job warns "Release commit … has no tag
v…: it is finished before this release" (it then finishes it). The
`release` job's "Find this commit's release" step prints what is missing
(`create-tag`, `create-github-release`, `move-major-tag`).

**Finishing it:**

1. A release stopped in `release` is also finished by the next release on
   `main`, which tags it before cutting its own; re-running it finishes it
   sooner.
2. Open the original run, the push to `main` that cut the release (its
   commit is the one before the release commit), and click **Re-run
   failed jobs**.
   - Stopped in `release`: the re-run finds the release and finishes what
     it is missing (see Shared release, "Re-running a release"), reports
     `published`, and `deploy`, `verify` and `evaluate-post` run after
     it.
   - Stopped in `deploy`: the re-run takes the same artifact by digest and
     deploys it, or skips because the target already runs it.
   - Stopped in `verify`: the re-run asks the target again. If it times
     out again, the target does not run the release: read the job summary
     for what it found, fix the cause, and re-run again.
   - Stopped in `evaluate-post`: the re-run asks again.
3. A failure that repeats on re-run is a fault, not a blip. Fix its
   cause, then re-run again:
   - A secret, permission, ruleset or target outside the repository: fix
     it there, then **Re-run failed jobs**.
   - The pipeline: release the fix from this repository (see "Rolling back
     a bad pipeline version" below), then **Re-run all jobs**, which runs
     the fixed pipeline.
   - The repository's own code, in `deploy` or after it: release the fix.
     Its run deploys, verifies and evaluates the newer version, which
     supersedes the stopped one; the stopped run is left as it is.
4. When the original run cannot be re-run (past 30 days, or its artifact
   is gone), there is no run to resume: `pipeline.yml` takes no release
   tag to finish. A release stopped in `deploy` or after it is superseded
   by the next release, as in step 3, and one stopped in `release` itself
   is finished by it, as in step 1; never tag it by hand (see "Never by
   hand" above).
5. Check the records in the table above, for the release's version.

`release.yml`, run by hand from the Actions tab, is a dry run: it shows
what a release run on that commit would do and changes nothing.

### Rolling back a bad pipeline version

Callers pin a major tag, so a release of this repository reaches every
caller on that major at its next run. A bad one is rolled back through
this repository's own pipeline:

1. On `dev`, `git revert` the commits that broke it, committed as
   `fix(<scope>): revert <what>` so semantic-release cuts a release from
   it. The self-test runs on the push and must pass.
2. Merge the promotion pull request. The release cuts the next version
   and moves the major tag onto it, so every caller runs the reverted
   pipeline from its next run, with no change of its own.
3. Runs that failed because of the bad version re-run with **Re-run all
   jobs**, or with a new push, never with "Re-run failed jobs": that
   keeps the pipeline commit the run started with, which is the bad one.
   Re-running all jobs is safe for the same reason every re-run is; on
   `main` it asks for one more pre-release evaluation.

A new major runs only on the canaries named in `pipeline.yaml` until it
has soaked (see Changing the pipeline). A bad new major is rolled back on
the canaries alone: each caller pins the previous major again, landed on its
`dev` and released through its own promotion, and `current_major` in
`pipeline.yaml` stays where it is. The fix goes out in a later release of
the new major.

Never move a major tag by hand. The release moves it only onto the
newest release of its major, so a re-run that finishes that release, or
the next release, moves a hand-placed tag straight back; and a tag
placed by hand skips the self-test that a release passes.

### Rolling back a bad deploy

A release that deploys and then misbehaves in production is rolled back
in two steps, both through the pipeline: first redeploy the previous
release, then release a fix.

1. **Redeploy the previous release.** Open the run on `main` that
   released the previous good version. In its graph, re-run the deploy
   stage's first job, `pipeline / deploy / plan`. GitHub re-runs it and
   every job after it: the deploy takes that run's artifact by digest,
   reads that the target runs the bad version, and deploys the good one;
   `verify` then checks the target runs it and writes
   `pipeline/verify (production)` on that release's commit, and
   `evaluate-post` asks for its evaluation again. Nothing is rebuilt and
   no release is cut. Per target:

   | Target | What the re-run does |
   |---|---|
   | Railway | uploads the good release's commit, which Railway builds, and once that deployment is healthy moves `production-deployed` to the good release's image |
   | Lambda | uploads the good release's zip, and fails unless the function's CodeSha256 is that zip's |
   | Cloudflare Pages | uploads the good release's site bundle as the production branch, carrying its `pipeline-deploy` version and digest |

   This works while that run can be re-run and its artifact is kept (see
   above). Past that, go straight to step 2.
2. **Release a fix.** On `dev`, revert the bad change (or fix it),
   committed so it releases (`fix(<scope>): …`), and merge the promotion
   pull request. The release deploys the next version, which replaces
   the redeployed one. Do not re-run the bad release's run: its deploy
   would put the bad version back.

Re-running the deploy of an older release's run is a rollback, and only
that. Once a newer release has deployed, re-running an older run's
failed jobs redeploys the older version.

A release that changed a database's schema or data cannot be undone by
running older code against it: check that the previous release works
against the database as it is now before step 1, and when it does not,
skip step 1 and fix forward with step 2.

In development, rolling back is step 2 alone: a push to `dev` deploys
development.

## Shared security workflow

`.github/workflows/security.yml` is a reusable workflow that runs four
controls:

| Job | Rule | Gating |
|---|---|---|
| `secret-scan` | SEC-001 / SEC-002 | yes — a detected secret fails the build |
| `dependency-audit` | SEC-003 | yes — a vulnerable resolved dependency fails the build |
| `static-analysis` | SEC-004 | no — advisory by design |
| `sbom` | SEC-005 | n/a — generates and retains a CycloneDX SBOM |

### Using it

Add one job to an existing workflow that triggers on `pull_request`:

```yaml
jobs:
  security:
    uses: mini-app-polis/.github/.github/workflows/security.yml@v2
    with:
      language: python
      package-manager: uv
```

The doubled `.github` in the path is correct: the first is the repository,
the second is the directory inside it.

### Inputs

| Input | Default | Meaning |
|---|---|---|
| `language` | `python` | `python` or `typescript` — selects the audit and SAST tooling |
| `package-manager` | `uv` | `uv`, `pip`, `pnpm` or `npm` — how dependencies are resolved before the audit |
| `sbom` | `true` | Generate and retain a CycloneDX SBOM |
| `gitleaks-version` | `8.28.0` | Pinned gitleaks release |
| `syft-version` | `1.29.1` | Pinned syft release |
| `self-test` | `false` | Also prove the GitHub advisory pass against known advisories. The pipeline's security stage turns it on for this repository (the `shared-workflows` profile); consumers leave it off |
| `working-directory` | `.` | The directory, within the checkout, holding the repository to check. For this repo's fixtures; consumers leave it. The secret scan reads the whole checkout's history whatever it says |

### Advisory sources

The dependency audit reads two sources, and a finding in either fails it:

| Language | First source | Second source |
|---|---|---|
| Python | pip-audit, on PyPI's vulnerability service (PyPA advisories) | GitHub's reviewed advisory database |
| TypeScript | osv-scanner, on OSV.dev | GitHub's reviewed advisory database |

The second source is what Dependabot alerts read. PyPA and OSV mirror it
but can lag: on 2026-10-24 GHSA-cx6f-vjhg-g3cc (virtualenv, high) was in
GitHub's database and in a Dependabot alert while both audits passed the
same lock. The GitHub pass asks `GET /advisories` about every locked
package, fails on **high** or **critical**, and lists lower severities
without failing. A finding names the package, the locked version, the
advisory id and the first patched version.

- It authenticates with the job's own `GITHUB_TOKEN`, for the rate limit
  only; no secret is added and the endpoint needs no permission.
- GitHub matches package names exactly, and stores some Python projects
  under more than one spelling (`PyYAML` and `pyyaml` carry different
  advisories), so a Python package is asked about under its lock name, its
  normalized name and its PyPI display name.
- The packages the first source leaves out (the project itself, git
  dependencies, and the fleet's own published libraries) are left out of
  this one too. A Python line that is not pinned with `==` is printed as
  unchecked.
- It fails rather than passes when it has nothing to check, or when GitHub
  or PyPI cannot be read after three attempts.
- `dependency-fix.yml` still fixes what pip-audit or osv-scanner finds; a
  finding only the GitHub pass makes is fixed by hand.

### Exceptions

An advisory with no fixed release can be excepted for one lockfile, for a
while, in an `osv-scanner.toml` beside that lockfile:

```toml
[[IgnoredVulns]]
id = "GHSA-xxxx-xxxx-xxxx"
ignoreUntil = 2027-01-27
reason = "Why it cannot be fixed now, and why it is not reachable."
```

osv-scanner honours the file for that lockfile, and the GitHub advisory pass
honours each entry that has an `ignoreUntil` date, reporting the finding as a
warning instead of failing. An exception covers a package only where every
lockfile holding it carries the same entry. On the date the finding gates
again, so an exception is renewed with a reason or removed, never forgotten.
The Node audit reads these files; the Python audit does not yet.

### Not required

Calling this workflow is one of two conformant shapes. A repo may equally
carry its own secret-scan, audit, SAST and SBOM steps inline —
ecosystem-standards SEC-002 through SEC-005 accept either. The shared
workflow exists so the tooling, the pinned versions and the gating
decisions live in one place rather than being copied into every repo and
drifting; it is not a mandate.

### Secret scanning is two halves

The workflow covers CI. SEC-001 asks for the same gitleaks in a local
pre-commit hook, which each repo must add for itself — a hook in this
repo does not run in yours. Copy `.pre-commit-config.yaml` from here.

## Shared evaluation trigger

`.github/workflows/evaluate.yml` asks api-kaianolevine-com to evaluate a
repository's conformance. The API hands the job to evaluator-cog and
acknowledges; the evaluation runs after the calling job is gone.

A repository's conformance changes when that repository changes, so its own
release is the event that should evaluate it. Before this, a daily cron
swept the whole fleet at 09:00 — which graded a release up to a day late and
re-graded twelve repositories that had not changed.

### Using it

On the canonical pipeline, the evaluation stages replace this job (see
Evaluation stages). Until a repository moves, add one job that runs after
your release job:

```yaml
jobs:
  release:
    ...
  evaluate:
    needs: release
    if: github.ref == 'refs/heads/main' && github.event_name == 'push'
    uses: mini-app-polis/.github/.github/workflows/evaluate.yml@v4
    secrets:
      api-key: ${{ secrets.CI_VALIDATOR_API_KEY }}
```

### Inputs

| Input | Default | Meaning |
|---|---|---|
| `scope` | `repo` | `repo` evaluates the calling repository; `fleet` evaluates every repository in the registry |
| `ref` | the default branch | Branch or tag to evaluate |
| `repo` | the calling repository | Repository name, without the org |
| `org` | the calling owner | Owning GitHub org |
| `mode` | `deterministic` | `deterministic` or `llm` |
| `api-url` | `https://api.kaianolevine.com` | Base URL of api-kaianolevine-com |
| `wait-seconds` | `0` | Pause before asking. For a repo whose release redeploys a service the evaluation needs |

`secrets.api-key` is required: the `ci-validator` machine key, held as an
organisation secret. It carries one scope, `evaluations.runs.create`, and
cannot write a finding — a leaked CI key can cause work to happen, but
cannot forge the result of that work.

### Two repos sweep, the rest do not

`scope: fleet` belongs to **ecosystem-standards** and **evaluator-cog**, and
to nothing else. A new rule catalog or a new evaluator invalidates every
repository's last result at once; every other release invalidates one. The
sweep also carries the three checks that scope to no repository at all
(EVAL-003, MONO-003, EVAL-007), which is why it is not merely a loop over
the single-repository path.

Nothing in the credential enforces that split — every repo's CI holds the
same key. What enforces it is which workflows pass `scope: fleet`, which is
a property of this file and its callers rather than of a secret.

### `wait-seconds` exists for exactly one repo

evaluator-cog's release redeploys the evaluator — the thing being asked.
Railway takes longer to swap a container than curl's retries cover, so a
request sent immediately reaches a process that is going away, or nothing.
That repo passes `wait-seconds: 120`. Everywhere else the default of zero
is correct and the step is skipped.

### It fails when the request does

The evaluation itself runs after this job ends, so the job cannot report on
it. What it does report is whether the request landed, and a rejected or
unreachable API fails the step. A silently dropped trigger leaves a
repository's conformance record frozen at its last good state while looking
healthy, which is the failure shape the fleet's delivery assertions exist to
catch.

It distinguishes three outcomes rather than collapsing them into one exit
code, because they need different people to fix them:

| What came back | What it means |
|---|---|
| 2xx | The API accepted the job. The evaluation runs after this job ends |
| Non-2xx with an HTML body | The edge refused the request and the API never saw it. A WAF or bot-protection problem, not authentication and not dispatch |
| Non-2xx with a JSON body | The API answered and refused. The error code says why — a missing scope, an unconfigured dispatcher, an unreachable evaluator |

The middle row is the one worth spelling out. A 403 from Cloudflare and a
403 from authorization are the same status code and entirely different
problems, and dumping a challenge page into a CI log leaves whoever reads
it to work that out for themselves.

## Shared test stage

`.github/workflows/python-test.yml` is the `test` job for a uv-managed
Python repo: `uv lock --check` (CD-020), `uv sync --locked`, `ruff check`,
`ruff format --check`, the type check, Terraform fmt and validate when
asked, pytest, and `facts check` when the repo has a `facts.yaml`. It is the
union of what the cogs ran inline, so adopting it removes no check a caller
had. The checks live in the composite action
`.github/actions/python-checks`, which the shared agent also runs on an
agent's change before it opens a pull request. Its uv is the release
`pipeline.yaml` pins (see Test stages).

```yaml
jobs:
  test:
    uses: mini-app-polis/.github/.github/workflows/python-test.yml@v4
```

In the canonical pipeline, `stages-test.yml` takes this job's place. It
runs the same checks through the same action, whose `stage` input splits
them into `lint`, `unit` and `integration` jobs; `python-test.yml` runs
them all in one job, as it always has.

| Input | Default | Meaning |
|---|---|---|
| `python-version` | `3.11` | Match the runtime the repo deploys to |
| `pytest-args` | `--cov=src --cov-report=term-missing` | Appended to pytest |
| `timeout-minutes` | `30` | How long the test job may run; raise it for a longer suite |

## Shared release

`.github/workflows/release.yml` runs semantic-release for the calling
repository. It wraps the composite action `.github/actions/semantic-release`,
which installs semantic-release and its plugins with `npm ci` from the
lockfile committed in `tools/semantic-release`, then runs semantic-release in
the caller's checkout. Every release in the fleet installs the same reviewed versions,
transitive dependencies included, and Dependabot moves them forward
(ecosystem-standards VER-006). The action's README says what is locked and
why `@semantic-release/npm` is not used.

### Using it

A release job that is only checkout and release calls the workflow:

```yaml
jobs:
  release:
    needs: [test, security]
    if: github.ref == 'refs/heads/main' && github.event_name == 'push'
    permissions:
      contents: write
      issues: write
      pull-requests: write
    uses: mini-app-polis/.github/.github/workflows/release.yml@v4
```

A repository whose `main` ruleset refuses direct pushes passes the promote
App's credentials, and the release checks out and pushes as the App, which
the ruleset lets through:

```yaml
    secrets:
      app-client-id: ${{ secrets.PROMOTE_APP_CLIENT_ID }}
      app-private-key: ${{ secrets.PROMOTE_APP_PRIVATE_KEY }}
```

A release job with steps of its own around the release (a dependency
install before it, a dispatch after it) keeps its job and replaces its
semantic-release install and run with the action:

```yaml
      - uses: mini-app-polis/.github/.github/actions/semantic-release@v4
        id: release
        with:
          github-token: ${{ secrets.GITHUB_TOKEN }}
```

Both expose the release stage's outputs:

| Output | Meaning |
|---|---|
| `published` | `true` when the commit has a release on the remote after the run: cut by it, or cut by an earlier run and finished by this one. `false` when there is nothing to release, and on every dry run |
| `version` | `X.Y.Z`, or empty |
| `tag` | `vX.Y.Z`, or empty when the commit has no release, as before. Now also set on a run that finished an earlier release, so a job that runs on it (a deploy) runs on the re-run too |
| `sha` | The commit the tag is on: the release commit, where `@semantic-release/git` makes one |
| `resumed` | Action only: `true` when an earlier run cut the release and this one finished it |

### Main only, one at a time

The release cuts a release on `main` only. On any other ref it refuses
before semantic-release runs, unless it is a dry run, or `ref` names a
`vX.Y.Z` tag on `main`, which it finishes and never cuts again.
`release.yml`'s job runs in the concurrency group
`release-<owner>/<repo>`, which never cancels a release in progress; a
repository that calls the action from its own job gives that job the same
group.

### Re-running a release

Running the release again on a released commit cuts nothing, and running
it again after it failed partway finishes it. Before semantic-release, the
action's `release-state.sh` looks for this commit's release: a `vX.Y.Z`
tag on it, or the release commit `@semantic-release/git` pushed on top of
it (`chore(release): X.Y.Z [skip ci]`, or `[skip actions]`). When there is one, semantic-release
does not run, and the action finishes what that release is missing:

| Stopped after | A re-run |
|---|---|
| the release commit, before the tag | tags the release commit and pushes the tag, makes the GitHub release, moves the major tag |
| the tag, before the GitHub release | makes the GitHub release from the release commit's notes, moves the major tag |
| the GitHub release, before the major tag | moves the major tag |

The tag is never moved once pushed, and the major tag moves only onto the
newest release of its major, in a repository that already keeps major tags,
so finishing an old release never drags it back. While a release commit has
no tag, a release of a later commit finishes it first (tag, GitHub release,
major tag, by `finish-unfinished.sh`) and then runs semantic-release, which
counts from that tag rather than cut the version a second time. So a release
stopped in `release` never holds up the ones after it: the next merge to
`main` finishes it, or re-running the stopped run does. The finished version
gets no publish of its own; the next release ships its changes. A dry run
says what it would finish and does nothing.

`release-state.sh` decides what is missing and changes nothing;
`finish-release.sh` does the git half; the GitHub release is one `gh release
create`; `finish-unfinished.sh` does both for each earlier unfinished release
commit before a new release. `scripts/check-release-resume.sh` proves the first two against a
scratch repository (see Running a stage twice).

### Publishing and notices after the release

A package publish or a fleet notice that semantic-release itself runs (an
`@semantic-release/exec` `publishCmd` or `successCmd`) does not run again on
a re-run, because semantic-release does not. A repository whose release
publishes something puts that publish, and any notice after it, in steps of
its own after the release step, on `published`:

```yaml
      - uses: mini-app-polis/.github/.github/actions/semantic-release@v4
        id: release
        with:
          github-token: ${{ secrets.GITHUB_TOKEN }}
      - name: Publish to PyPI
        if: steps.release.outputs.published == 'true'
        env:
          VERSION: ${{ steps.release.outputs.version }}
          TAG: ${{ steps.release.outputs.tag }}
        run: |
          # Already there: an earlier run published it.
          if curl -sf "https://pypi.org/pypi/miniapppolis-common-utils/${VERSION}/json" >/dev/null; then
            echo "miniapppolis-common-utils ${VERSION} is already on PyPI."
            exit 0
          fi
          git checkout "${TAG}"
          uv build && uv publish --trusted-publishing always
```

Each such step makes itself safe to repeat, since `published` is `true` on
every re-run of a released commit: a publish skips a version the registry
already has (or uses the registry's own skip, such as `uv publish
--check-url https://pypi.org/simple/`), and a notice is one its receiver takes twice without harm (a
`repository_dispatch` that re-locks onto a version already locked changes
nothing). A caller of `release.yml` does the same in a job that needs the
release job and runs `if: needs.release.outputs.published == 'true'`,
checking out `needs.release.outputs.tag`.

A `python-library` on the pipeline does not publish from its release at
all: its `publish` job runs the `pypi-publish` action after `pipeline`,
which does all of this for it (see Publishing a Python library).

### Inputs

| Input | Default | Meaning |
|---|---|---|
| `dry-run` | `false` | Work out the next version and the notes, and change nothing |
| `node-version` | `22` | Node.js version semantic-release runs under |
| `git-author-name` | empty | Author and committer name of the release commit; empty keeps semantic-release-bot |
| `git-author-email` | empty | Author and committer email, used with `git-author-name` |
| `artifact-name`, `artifact-digest` | empty | Workflow only: the build stage's outputs. The release takes that artifact, refuses it on a digest mismatch, and sets `PIPELINE_ARTIFACT_DIR` to it for semantic-release (see Build stage) |
| `github-token` | the job's token | Action only: the token semantic-release pushes and creates the release with |
| `ref` | empty | A `vX.Y.Z` tag on `main` to finish rather than the run's commit: the release reconciler's `ref`. `release.yml` checks it out. Never cut again |

Run by hand from the Actions tab, `release.yml` is a dry run of this
repository's own next release.

## Shared Lambda deploy

`.github/workflows/lambda-deploy.yml` uploads a cog's function zip and
fails unless the checksum AWS reports is the zip's. Given the build stage's
`artifact-name` and `artifact-digest`, it deploys that artifact's zip;
given `ref`, it builds the zip from the lockfile and proves it starts in
Lambda's own runtime with the `lambda-zip` action, the one the build stage
runs. Each cog's `infra/`
owns the function's configuration; this owns only its code.

```yaml
jobs:
  deploy:
    needs: release
    if: needs.release.outputs.tag != ''
    permissions:
      id-token: write
      contents: read
    uses: mini-app-polis/.github/.github/workflows/lambda-deploy.yml@v4
    with:
      ref: ${{ needs.release.outputs.tag }}
      handler: deejay_cog.worker.lambda_handler
      architecture: x86_64
      role-arn: ${{ vars.AWS_DEPLOY_ROLE_ARN }}
      region: ${{ vars.AWS_REGION }}
      function-name: ${{ vars.AWS_FUNCTION_NAME }}
```

Called as a job after `release`, never `on: release` — semantic-release
publishes with `GITHUB_TOKEN`, and GitHub starts no workflows from that
token's events. A job that must run on the new code (evaluator-cog's fleet
sweep) `needs: deploy`.

| Input | Default | Meaning |
|---|---|---|
| `ref` | empty | The release tag to build. Not used with `artifact-name` |
| `artifact-name`, `artifact-digest` | empty | The build stage's outputs: deploy that artifact's zip instead of building. Both or neither |
| `handler` | *(required)* | `module.function`, as `handler` in the cog's `infra/worker.tf` |
| `architecture` | *(required)* | `x86_64` or `arm64`, as `architectures` in `infra/worker.tf`. The deploy refuses a function whose architecture differs, and an artifact built for another |
| `python-version` | `3.11` | As `runtime` in `infra/worker.tf` |
| `strip` | *(none)* | Top-level paths to drop from the zip because the cog never imports them. boto3 is always dropped |
| `role-arn`, `region`, `function-name` | *(required)* | From the cog's `terraform output` |
| `version` | empty | The version being deployed, for the summary and the deploy decision |
| `environment` | empty | The GitHub Environment the job runs in; the deploy stage passes `production` for a production deploy |
| `skip-if-deployed` | `false` | Read the function's CodeSha256 first and skip when it is already this zip. The deploy stage sets it |
| `result-name` | empty | Also keep `{function, deployed, version}` in the run as an artifact of this name: the deploy stage reads each function's when it deploys several (see Several Lambda functions) |

Its outputs are `deployed-version` and `deployed`, as the deploy stage's.

### Three guards, because one was not enough

1. **Wheels are chosen for the target, not the runner** —
   `--python-platform <arch>-manylinux_2_17` for the Amazon Linux 2
   runtimes. Left to itself uv picks what the Ubuntu runner can load.
2. **No compiled library may need a newer glibc than the runtime has.**
   Names the offending file.
3. **Every module imports, and the handler answers a probe record, inside
   `public.ecr.aws/lambda/python:<version>`** for the target architecture
   (arm64 under QEMU). A pass means the function will start.

Each exists because of the one before it failing. The deploy these replace
chose wheels for the runner and checked imports on the runner: deejay-cog's
first deploy passed that check and failed at import on Lambda (cryptography
needing GLIBC_2.28, runtime has 2.26), and evaluator-cog had been shipping
x86_64 builds of pydantic-core and cryptography to an arm64 function
without tripping it only because nothing it ran imported them.

## Shared Railway plan and apply

`.github/workflows/railway-plan.yml` and `railway-apply.yml` drive a
repository's Railway Infrastructure as Code (`.railway/railway.ts`) the way
mini-app-polis/infra drives Terraform: plan on the pull request into
`main`, plan again and apply on the push to `main`, and refuse destructive
changes unless the pull request is labelled **`allow-destroy`**. Nothing is
applied from a workstation. db-ops carried the first pair (MINI-67); they
moved here when three more repositories took up the pattern (MINI-70).

```yaml
# .github/workflows/railway-plan.yml
on:
  pull_request:
    branches: [main]
    types: [opened, synchronize, reopened, labeled, unlabeled]
    paths: [".railway/**", ".github/workflows/railway-plan.yml"]
permissions:
  contents: read
jobs:
  plan:
    uses: mini-app-polis/.github/.github/workflows/railway-plan.yml@v4
    secrets:
      railway-token: ${{ secrets.RAILWAY_TOKEN }}

# .github/workflows/railway-apply.yml
on:
  push:
    branches: [main]
    paths: [".railway/**", ".github/workflows/railway-apply.yml"]
  workflow_dispatch:
permissions:
  contents: read
  pull-requests: read
jobs:
  apply:
    if: github.ref_name == 'main'
    uses: mini-app-polis/.github/.github/workflows/railway-apply.yml@v4
    secrets:
      railway-token: ${{ secrets.RAILWAY_TOKEN }}
```

The plan is `railway config plan`, written to the job summary (values are
redacted by the CLI). The apply plans again and runs `railway config apply
--yes`: as in infra, what lands is `main` as it is when it lands, not a
pinned artifact, and nothing is applied when the plan is empty.

A plan that destroys anything — a `  - Delete …` line, counted in
`N to destroy` — fails the pull request's `plan` check unless the pull
request is labelled **`allow-destroy`**; the check re-runs on `labeled` /
`unlabeled`, lists exactly what goes, and passes. The apply checks the same
label on the pull request the merge came from before passing the CLI's
`--confirm-destructive`, without which it refuses destructive changes
anyway.

**The token picks the environment.** A Railway project token is scoped to
one environment, and each repository keeps its own as a secret — never an
account, workspace or org-wide token. A service that also runs in
development adds a job to its apply on the `dev` branch, passing a
development-scoped token (`RAILWAY_TOKEN_DEVELOPMENT`),
`environment: development` and `allow-destroy: always`: work is committed
straight to `dev`, so there is no pull request to label, and development is
where a mistake in the file should show up first.

| Input | Workflow | Default | Meaning |
|---|---|---|---|
| `environment` | both | `production` | Names the run and its concurrency group. It does not choose the environment; the token does |
| `allow-destroy` | apply | `label` | `label`: destructive changes need the `allow-destroy` label. `always`: they always apply |
| `blocked-window` | apply | *(none)* | `<DD> <HH>-<HH>` UTC, hours inclusive, in which the apply refuses to run. db-ops passes `"02 09-10"`, its drill window |
| `blocked-window-reason` | apply | *(generic)* | Printed when the apply refuses |

**Branch deploys are a setting in `railway.ts`.** A service whose source is
`github("<org>/<repo>", { branch: "main", checkSuites: false })` is
deployed by Railway on every push to that branch, which is how the fleet
deploys today. A service on the canonical pipeline declares
`image("ghcr.io/<org>/<repo>:<environment>", { autoUpdates: { type: "disabled" } })`
instead: Railway then deploys only when the pipeline's deploy stage asks,
and only the image the stage put under that tag (see Deploy stage, and
Moving a repository's deploys onto the pipeline). The change is planned and
applied like any other.

Pinned here, so a bump is one change for the fleet: Railway CLI 5.68.0.
Both install the IaC SDK from `.railway/package.json`
(`npm ci --prefix .railway`), because a Python repository has no root
`package.json`. Fork pull requests get no plan: they get no secrets.

## Shared dev → main promotion

`.github/workflows/promote.yml` runs on every push to `dev`. When `dev` has
commits `main` lacks (merge commits aside), it opens a `chore: promote dev
to main` pull request, or rewrites the open one's description to list what
the next release will contain. It never merges.

```yaml
name: promote
on:
  push:
    branches: [dev]
permissions:
  contents: read
jobs:
  promote:
    uses: mini-app-polis/.github/.github/workflows/promote.yml@v4
    secrets: inherit
```

It opens the pull request as a GitHub App rather than as
`github-actions[bot]`, because GitHub holds every `pull_request` run on a
bot-opened pull request for manual approval. The App needs Pull requests:
write and Contents: read, is installed on the org, and is configured
through two org secrets, `PROMOTE_APP_CLIENT_ID` and
`PROMOTE_APP_PRIVATE_KEY`. Their values live in Doppler, and Doppler's
GitHub sync writes them to the org's Actions and Dependabot secrets; they
are never set by hand in GitHub. Without them the job fails and names
them.

## Shared auto-merge into dev

`.github/workflows/automerge.yml` merges a pull request into `dev` when
every check on its head commit has passed. Merging into `main` stays
manual, through the promotion pull request.

```yaml
name: automerge
on:
  workflow_run:
    workflows: [CI]   # every workflow that runs on pull_request
    types: [completed]
permissions:
  contents: read
  pull-requests: read
  checks: read
  statuses: read
jobs:
  automerge:
    uses: mini-app-polis/.github/.github/workflows/automerge.yml@v4
    secrets: inherit
```

- **Majors included.** `dev` is where changes get exercised; the manual
  merge to `main` is the gate, with the reviewer's findings holding it
  until resolved. Drafts and anything not based on `dev` are not merged,
  and a repository can hold back branches by pattern with the
  `skip-branch-pattern` input (e.g. `"/majors-"`).
- **Waits for checks from outside Actions.** Cloudflare Pages reports a
  check that triggers no workflow when it finishes, so a pending check is
  polled for up to `pending-wait-seconds` (default 600) before the run
  gives up.
- **Merges as the promote App**, so the push to `dev` runs CI and refreshes
  the promotion pull request. The App needs Contents: read and write for
  this; `promote.yml` still mints a read-only token.
- **Secrets** go in the org's Dependabot secrets as well as its Actions
  secrets, since a Dependabot-triggered run sees only Dependabot secrets.
  Doppler's GitHub sync writes both.
- **Runs from `main`'s copy** of the consumer's file, like every
  `workflow_run` workflow, so it starts working after the first promotion.

## Shared agent

`.github/workflows/agent.yml` runs headless Claude Code on one board task in
the calling repository and opens a pull request, ready for review, into
the branch it was started on: `dev`, or `main` in this repository, its own caller.
task-manager-cog dispatches it for a Ready task and applies the result it
reports; see that repository's README for which tasks it takes. Each
repository the agent may change has a thin `workflow_dispatch` caller (the
usage is in the workflow's header), and having that caller is what makes a
repository a target.

- **The agent's code never shares a machine with a credential that can
  write.** The run is three jobs. `preflight` checks the inputs and that the
  secrets are set. `agent` runs the model, the repository's checks and the
  repairs, with only the Anthropic key. `land` starts on a clean machine,
  holds the App's key and the API key, pushes `agent/<task>-<run>`, opens the
  pull request and reports.
- **The hand-over is untrusted.** The agent's job passes its result and a
  patch on as an artifact, kept for a day. `scripts/agent_change.py` checks
  every field, refuses a patch that touches a workflow file, and puts the
  rest into git's index without writing its files to disk or running
  anything from it. `scripts/test_agent_change.py`, run by the self-test,
  also fails if a step in the agent's job names any other secret: a job is
  given every secret its steps name, even one that only asks if it is set.
- **Merged like any other change into `dev`.** `automerge.yml` takes it
  once every check on its head has passed; the promote pull request, where
  the reviewer's findings hold the merge until resolved, is the gate before
  `main`. Into `main` (this repository) a person merges it.
- **Nothing is retried.** A run that reaches its budget, errors, changes
  nothing or touches a workflow file opens no pull request.
- **CI's test stage gates the pull request.** In a uv repository the
  `python-checks` action runs on the agent's change, with the inputs the
  repository's own `ci.yml` passes to `python-test.yml`, and the prompt
  lists those same commands. A failure gets repairs, each followed by the
  stage again: up to three, while the run's whole cost stays under the
  task's budget plus `repair-budget-usd` (default 0.50 USD), so one task's
  cap is unchanged. If the stage still fails, the branch is pushed for a
  person to look at, no pull request is opened, and the run reports failed
  with what the agent last said it needs; task-manager-cog puts the task
  back in progress.
- **Unclear tasks go back to refining.** An agent that finds its task
  unclear or undetermined changes nothing and ends with `QUESTION:` lines.
  The run reports `needs_refining` with those questions and pushes nothing,
  even if it changed files; task-manager-cog moves the task back to
  refining.
- **Answers the Done when.** An agent that finishes its task ends with one
  `ANSWER:` line per Done when item, in the task's order, each naming its
  evidence (tests, files, checks); a repair's answers, when it gives them,
  replace the first run's.
- **Always reports** its outcome, cost and pull request with its Done when
  answers (or its questions) to api-kaianolevine-com with the task-agent
  key, which may post a result and nothing else. task-manager-cog posts a
  succeeded run's result on its task as the `Handed off:` comment, the
  answers as a numbered list, one item per Done when item, which is what
  its Review check reads, and moves the task to Review. The
  task closes when a `Landed:` comment confirms green CI on dev, from
  whoever confirms it.
- **Toolchains** follow the repository's lock file: uv, pnpm, npm or
  Terraform, plus PyYAML for Python scripts under `scripts/` in a
  repository without `uv.lock`. Each sets up the dependencies before the
  agent starts and allows its check commands (`uv run`, `pnpm run`,
  `npm run`, `terraform fmt` and `validate`, `python3 scripts/`).
- **Postgres, when the caller asks.** `postgres: true` starts a pgvector
  Postgres 16 on `localhost:5432` (database `postgres-db`, which must end
  in `_test`) before the agent runs, as a `ci.yml` runs it as a service,
  and sets `TEST_DATABASE_URL` for the agent and CI's test stage. It is a
  `docker run` step, since `services:` cannot depend on an input.
- **Coverage data is never committed.** `.coverage` and `.coverage.*` are
  left out of what counts as a change and of the commit, whatever the
  repository's `.gitignore` says.
- **`dry_run`** proves the checkout, toolchain, CI's test stage on the
  unchanged branch, the hand-over between the jobs, App and API key without
  calling the model, pushing or posting.
- **Secrets:** `AGENT_ANTHROPIC_API_KEY`, `AGENT_APP_CLIENT_ID`,
  `AGENT_APP_PRIVATE_KEY` and `TASK_AGENT_API_KEY`, as organisation
  secrets written by Doppler's GitHub sync. The sync scopes an org secret
  to all repositories, not chosen ones, so what limits the agent is the
  App: it needs Contents, Pull requests and Actions read and write, and is
  installed on the target repositories only.
- **Runs only from the default branch's caller**: `workflow_dispatch`
  needs the caller on `main`, so a new target starts working after its
  first promotion.

## The pull request reviewer

`.github/workflows/review.yml` reviews promote pull requests (`dev` into
`main`) against the owner's coding standards (ecosystem-standards
ADR-0019). The promote is the one review gate for all work, an agent's and
a working session's alike; other pull requests, the agent's into `dev`
included, are not reviewed. The pipeline runs it on a promote's run. `scripts/review.py` is the review:

- **The free filter first.** A promote whose changes are only lockfiles,
  generated or release files (`facts.json`, `CHANGELOG.md`), documentation,
  or dependency and version lines in `pyproject.toml` or `package.json` is
  skipped with a one-line comment and no model call. One with a thread of an
  earlier review still open is reviewed all the same: the change may be that
  thread's fix, and only a review resolves it.
- **One model call.** The coding standards' reviewer instructions (the
  published catalog's `reviewer_instructions`) and the repository's file
  map are a cached prefix (read from the catalog response's `data`); the
  diff, each line led by its number in the new file, and the changed files
  in full follow, under a size cap. The model returns structured findings through one
  forced tool call, never an agent loop.
- **One GitHub review.** A summary, the head commit's failing checks and a
  file-by-file walkthrough, with every finding as a thread carrying its
  severity and rule: on its lines, with a suggestion block (GitHub's
  commit-suggestion button) wherever the fix is an edit of those lines; on
  the file, with the suggested lines as text, when the lines are outside the
  diff; or on a file the promote does change, naming the real place, when it
  is about one it does not.
- **Every finding asks for something.** The `post_review` schema requires
  each finding to say what it asks: `change` (the message names the change)
  or `question` (one only the owner can answer), or `nothing`. The
  instructions tell the model to settle a doubt from the files provided
  before posting, and to leave out a finding that turns out to be wrong. A
  finding that asks for nothing (no defect, acceptable as is, noted for
  awareness, withdrawn) is not posted at any severity; the run log prints how
  many were dropped, with their text. Severities stay each rule's own, and
  there is no second call to filter.
- **Incremental.** A new push is reviewed only from the last commit
  reviewed, which the API keeps; a head already reviewed is left alone.
- **Capped and recorded.** Before the call it estimates the cost (four
  characters a token, the prefix as a cache write, the output at its
  limit) and reads the month's spend from the API. A review over the
  per-review cap, or past the monthly cap, is skipped with a comment; a
  promote stops one review short of the monthly cap, so a command can
  still run. Every run, reviewed or skipped, is
  recorded through `POST /v1/reviews/runs` with its cost and findings by
  severity.
- **An open finding holds the promote.** infra's `main` ruleset requires
  review conversations resolved before a merge, and every finding, whatever
  its severity, is one. An empty suggestion is left out, since as a
  suggestion block it would delete the lines.
- **A promote waits for its review.** infra's ruleset also requires the
  check `pipeline / review / finished`, which reports once the review of the
  promote's current head is over, so a promote cannot merge before its
  findings are posted. It passes whatever came of the review: open threads
  are what hold the promote. A review skipped by the free filter or a cap
  says so in its comment, and one that failed or timed out is said on the
  promote with a link to its run, so an outage never holds a merge. The
  review job itself continues on error and is not the required check. On any
  other pull request into `main` the check is skipped, which GitHub counts as
  passed. The name comes from the job names in `pipeline.yml` and
  `review.yml` and from the caller's job, `pipeline`: renaming one means
  changing infra's `modules/pipeline-ruleset` with it.
- **Every finding gets an outcome at once.** When the review posts findings,
  the same job runs Claude Code on the promote's head with them (the
  `command` model of `REVIEW_MODELS`, under `REVIEW_BUDGET_PER_COMMAND_USD`
  and the month's cap), and each thread gets a reply with one of:

  | Outcome | What happens | The thread |
  |---|---|---|
  | `FIXED` | The change is formatted (`ruff format`, from the repository's locked environment, when it has a `pyproject.toml`) and pushed on a `review-fix/<promote>-<sha>` branch as the agent App and opened as a pull request into `dev`, which automerge takes once its checks pass. The promote gets a `Fixing:` comment with its link. | Open until the next review sees the fix and resolves it. |
  | `ACCEPTED` | WARN and INFO only: the code is right as it is, and the reason is posted. A finding that only asks to confirm a working design is accepted, and so is an INFO the run is unsure of. | Resolved. Reopen it to disagree. |
  | `NEEDS OWNER` | It names a real risk or a change in behaviour that nothing in the repository settles, and the question is posted. | Open. |

  What it leaves open is the owner's: apply the suggestion, push a fix, or
  resolve the thread (a reply saying why helps). That includes an ERROR the
  run did not fix, which it may never accept, and a finding with no outcome:
  a cap was reached, the run failed, or its change touched a workflow file
  and was dropped. A `dev` head that merged a review fix is reviewed, and its
  findings are accepted or left open but never fixed again, so a fix never
  chases its own findings. A thread left with no reply at all, because a cap
  or an outage kept the run from it, is taken up by the next review, or by
  rerunning the promote's CI on the same head; one with any reply is not
  tried again. The run is recorded as a command run. The caller
  passes `AGENT_APP_CLIENT_ID` and `AGENT_APP_PRIVATE_KEY` (pipeline.yml
  does).
- **Later reviews settle earlier threads.** Each review reads its own threads
  still open from earlier reviews and asks the model about each one with the
  change. One it finds addressed, fixed or no longer applying, gets a reply
  ("Addressed at `<commit>`") and is resolved with the agent App's token, since
  the workflow's token may not resolve a thread. Without the App's secrets the
  reply is posted and the thread stays open for the owner to resolve. A thread
  still open is not posted again as a new finding.

### Inputs

| Input | Default | What it is |
|---|---|---|
| `severities` | `ERROR,WARN,INFO` | The severities posted: the repository's strictness. A caller sets it through the pipeline's `review-severities`. |
| `max-context-chars` | `300000` | The cap on the diff and files sent. |
| `max-output-tokens` | `4096` | The model's output limit. |
| `api-url` | `https://api.kaianolevine.com` | Where runs are recorded. |

### Secrets and variables

All organization-level, synced from Doppler by infra:

| Name | Kind | What it is |
|---|---|---|
| `REVIEWER_API_KEY` | secret | The reviewer machine's API key. Without it nothing is reviewed or recorded. |
| `REVIEWER_ANTHROPIC_API_KEY` | secret | The reviewer's own Anthropic workspace, with its own spend limit. |
| `REVIEW_MODELS` | variable | `{"promote": model, "agent": model, "command": model, "harvest": model, "codebase": model}`: the small model for promotes, the stronger for agent pull requests, and the ones that chat and commands, the harvest and the codebase review run. |
| `REVIEW_MODEL_PRICES` | variable | `{model: {"input", "output", "cache_write", "cache_read"}}`, USD per million tokens. A model without a price is not run. |
| `REVIEW_BUDGET_PER_REVIEW_USD` | variable | The cap on one review's estimate. 0 skips every review. |
| `REVIEW_BUDGET_MONTHLY_USD` | variable | The cap on the month's recorded spend. 0 skips every review. |
| `REVIEW_BUDGET_PER_COMMAND_USD` | variable | The cap on one chat or command run. 0 skips every command. |
| `REVIEW_BUDGET_PER_HARVEST_USD` | variable | The cap on one harvest's model calls. 0 groups nothing. |
| `REVIEW_BUDGET_PER_CODEBASE_USD` | variable | The cap on one codebase review, both its sessions together. 0 reviews nothing. |
| `REVIEW_BUDGET_CODEBASE_MONTHLY_USD` | variable | The cap on the month's codebase reviews, apart from the reviewer's own. 0 reviews nothing. |
| `REVIEW_CODEBASE_MAX_FINDINGS`, `REVIEW_CODEBASE_MAX_IMPROVEMENTS` | variable | The most findings and improvements one codebase review's task holds. |
| `REVIEW_CODEBASE_REPOSITORIES_MONTHLY` | variable | The most repositories a month's codebase reviews take. 0 takes none. |
| `REVIEW_OWNER_LOGIN` | variable | The one GitHub login whose `/reviewer` comments run commands. Unset runs none. |

### The dry-run

`python3 scripts/review.py estimate` takes pull requests (`owner/repo#N`)
with the models, prices, output limit and context cap, and reports each
one's kind, whether the free filter skips it, and the estimated tokens and
cost of its review, from GitHub alone: no model call and no write. The caps
are set from it before the first paid review.

```bash
python3 scripts/review.py estimate mini-app-polis/watcher-cog#312 \
  --models "$REVIEW_MODELS" --prices "$REVIEW_MODEL_PRICES" \
  --output-tokens 4096 --max-context-chars 300000
```

### Chat and commands

`.github/workflows/review-command.yml` answers the owner on an agent or
promote pull request. A comment by the login in `REVIEW_OWNER_LOGIN` that
contains `/reviewer` runs `anthropics/claude-code-action` on that pull
request, with the comment as the instruction:

| Comment | What happens |
|---|---|
| `/reviewer why does this retry twice?` | Answers in a comment on the pull request. |
| `/reviewer fix the CODE-007 finding in deploy.sh` | Fixes the finding and commits to the pull request's branch. |
| `/reviewer add docstrings to the new functions` | Adds them and commits. |
| `/reviewer add tests for the retry` | Adds tests and commits. |
| `/reviewer resolve the merge conflict` | Merges the base branch in, resolves the conflict and commits. |

Commits go only to the pull request's own branch, never to `main`.
Comments by anyone else, and comments on other pull requests, do nothing.
Nothing runs on a schedule: it costs only when used. Each run is capped at
`REVIEW_BUDGET_PER_COMMAND_USD` (Claude Code stops at its own estimate),
and stops at the month's `REVIEW_BUDGET_MONTHLY_USD`, which reviews and
commands share; a command it cannot run is skipped with a comment. Every
run is recorded through `POST /v1/reviews/runs` as kind `command`, with the
cost Claude Code reports. It blocks nothing and is not a required check.

A repository answers commands once it has this thin caller as
`.github/workflows/review-command.yml`; this repository is its own caller:

```yaml
name: review-command
on:
  issue_comment:
    types: [created]
permissions: {}
jobs:
  command:
    uses: mini-app-polis/.github/.github/workflows/review-command.yml@v4
    permissions:
      contents: write
      pull-requests: write
      issues: write
    secrets: inherit
```

It reads `REVIEWER_API_KEY` and `REVIEWER_ANTHROPIC_API_KEY`, and the
variables `REVIEW_OWNER_LOGIN`, `REVIEW_MODELS` (its `command` model),
`REVIEW_BUDGET_PER_COMMAND_USD` and `REVIEW_BUDGET_MONTHLY_USD`.

### The harvest

`.github/workflows/harvest.yml` grows the coding standards from review
(ecosystem-standards ADR-0019, section 3). Once a month, and by hand,
`scripts/harvest.py`:

1. **Collects** from the organization's pull requests updated in the last
   month: the reviewer's inline comments, with whether their thread was
   resolved; the owner's own comments and replies; and the owner's replies
   that start with `remember:`. It adds the notes in the coding standards'
   `inbox/` and the titles in `rejected.md`.
2. **Proposes** candidates: every `remember:` reply becomes one, in the
   owner's words; the other points are grouped into candidates with one
   model call per batch, phrased without naming any codebase. A candidate
   matching a recorded rejection is dropped.
3. **Opens one pull request** to ecosystem-standards (into `dev`, as the
   promote App), adding the candidates to `coding-standards/general.yaml`
   with the next `CODE-` IDs, each listed in the description with the
   comments or notes it came from. Nothing becomes a rule until the owner
   merges it; a rejected candidate is recorded in `rejected.md`.

A run by hand is a dry-run unless `live` is set: no model call and nothing
written, only the batches and their estimated cost. The monthly run is
live, capped at `REVIEW_BUDGET_PER_HARVEST_USD` and the month's
`REVIEW_BUDGET_MONTHLY_USD`; at 0 it groups nothing and proposes only the
`remember:` replies. Its cost is recorded through `POST /v1/reviews/runs`
as kind `harvest`. It reads `REVIEW_MODELS` (`harvest`) and
`REVIEW_MODEL_PRICES` like the reviewer.

A `remember:` reply writes nothing when it is made; the harvest reads it.
Whether a suggestion was applied or dismissed is not read: GitHub records
neither on the comment.

### The codebase review

`.github/workflows/codebase-review.yml` reviews one repository's existing
code against the goal `ecosystem.yaml` gives it (ecosystem-standards
ADR-0021). Once a month it reviews up to `REVIEW_CODEBASE_REPOSITORIES_MONTHLY`
active repositories, one after another: those never reviewed, then the one
reviewed longest ago, passing over any whose last review has no outcome
recorded yet. By hand it takes one repository's name or, with none, the ones
the month would take. A run by hand is a dry-run unless `live` is set: the repository's size, the
estimated cost and whether a review could start, with no model call and
nothing written. A live run of `scripts/codebase_review.py`:

1. **Looks** through the repository's `dev` with Claude Code, for whether it
   does what its goal says, wrong or silent failures, security, weak tests,
   unneeded code, documents that no longer match, and industry practice. It
   writes each result down as it finds it, so one that stops at its budget
   keeps what it has.
2. **Checks** every result in a second session with a fresh context, which
   drops what the code does not bear out or what needs nothing done, and
   weighs the rest against each other. Each verdict names the result it is
   about; one that names another is not used.
3. **Keeps** the most important up to the limits, records them with the cost
   through `POST /v1/reviews/runs` as kind `codebase`, and files one
   `cowork` task through `POST /v1/tasks`, which also says how many results
   were left out and which parts were not opened.

Both sessions can look things up in `infra` and `common-python-utils`, so
something handled there is not reported as missing.

Once every active repository has been reviewed since the last time, the month
starts with the ecosystem as a whole, under the same caps. That review works
from the goals, the READMEs, ADRs, contracts, workflows and infrastructure,
and each repository's latest review, and opens other code where those point
to something. Its task is a short assessment and a few suggestions, each with
its evidence, trade-off, rough size and what happens if nothing is done. By
hand it is the repository named `ecosystem`.

A session goes through the task with the owner. What became of each number
is written in ecosystem-standards' `codebase-reviews/`, which the next
review of the same repository reads along with the earlier results.

- **Cost.** The look may use three quarters of
  `REVIEW_BUDGET_PER_CODEBASE_USD` and the check whatever is left. Claude
  Code stops at the first step past its budget, so a review can end slightly
  over. One starts only when the rest of
  `REVIEW_BUDGET_CODEBASE_MONTHLY_USD` covers a whole review, and when the
  API that is running takes the task it will file. A repository the month's
  budget did not reach goes first the next month.
- **Never paid for twice.** A re-run does not review. When a run recorded its
  review and could not file the task, a new run with `file-only` files it
  from the record, with no model call.
- **Read-only.** The sessions run no command, fetch no address (pages are
  read through search) and write nowhere but their own notes. The
  repository's own settings, hooks and servers are ignored.
- **Private.** This repository's logs are public. The script prints counts
  and costs, reports an error by its status or kind, and never prints what a
  session said; the workflow uploads no artifact.

## The dev fixer

`.github/workflows/fix.yml` fixes a push to `dev` that failed its stages,
in the same run: the pipeline calls it last on every push to `dev`, and
`scripts/fix.py` decides. No board task is filed; the fix is the run's.

- **What is fixed.** A failure that is not transient, on a commit that is
  still `dev`'s head, with a promote open and no fix pull request open. A
  run whose every failed job's log matches a transient cause
  (`scripts/transient-causes.json`) is left to the task manager's hourly
  sweep, which reruns it once. A failed dependency audit or security job is
  dependency-fix's. A commit that merged a fix, a review fix or an agent's
  change is left for a person, so a fix never fixes its own failure.
- **How.** Claude Code on the failed commit, with the end of each failed
  job's log, under the reviewer's command budget
  (`REVIEW_BUDGET_PER_COMMAND_USD`) and the month's cap
  (`REVIEW_BUDGET_MONTHLY_USD`). It may not touch `.github/workflows` or
  weaken a check. Just before it pushes, `dev`'s head is checked again; if
  `dev` has moved, it stands down. Otherwise the change goes on a
  `fix/dev-<sha>` branch and a pull request into `dev`, opened as the agent
  App so its checks run and automerge takes it, and the promote is told
  `Fixing: <run>, <pull request>`. A failure it declines is said on the
  promote. Its cost is recorded against the promote, as a command run.
- **One at a time.** One fixer a repository: a concurrency group, and no
  fix while a fix pull request is open.
- **Standing down.** On a push to `dev` whose stages passed, each open fix
  pull request made for an older commit is closed, since its failure is
  gone.
- **Working sessions.** While a fix pull request is open for a failure, a
  cowork session leaves that failure alone. Closing the pull request hands
  it back.
- **There is no grace period.** The fixer starts as soon as the stages fail;
  a person's own push first makes it stand down.

The agent App needs Actions read on its installation to read the run's
jobs and logs. A caller without the App or the reviewer's keys is not
fixed.

## Fleet-wide re-locks

Two workflows here are not called by anything. They run in this repository,
find every repository the promote App is installed on that has a `uv.lock`
on `dev` (for `dependency-fix.yml`, or a `pnpm-lock.yaml` or a
`package-lock.json`), and re-lock each one, opening one `fix(deps)` pull
request into `dev` per repository.
`automerge.yml` merges it once CI is green, and it reaches `main` through
the promotion pull request like anything else.
Both open or refresh their pull request with `scripts/open-lock-pr.sh`: the
branch is one commit on top of `dev`, and is left alone, not re-pushed, when
it already carries the same lock on the current `dev`.

| Workflow | Trigger | Re-locks | Branch |
|---|---|---|---|
| `dependency-fix.yml` | once a day (10:23 UTC), by hand, or dispatched for one repository when its build fails the dependency audit | each package the dependency audit (SEC-003) flags, to the smallest version that clears it | `security-fix/deps` |
| `commons-update.yml` | a library's release run, as its `commons-update` job after `publish`, or by hand | one fleet library, to the version just released | `commons-update/<package>` |

### dependency-fix in a pnpm repository

pnpm cannot re-lock one package to a chosen version, so the fix is written
into `package.json` and the lock re-resolved from it
(`scripts/fix-vulnerable-pnpm-deps.py`), against the same osv-scanner audit
security.yml runs:

- **A direct dependency** at the flagged version has its declared range
  raised to the fixed version, keeping its `^`, `~` or exact form.
- **A transitive one** gets a `pnpm.overrides` entry for its release line,
  `"name@7": "^7.29.0"`, or `"name@>=0.24.0 <0.25.0": "^0.25.0"` when the fix
  is past the line. pnpm applies a keyed override only where the range a
  dependent asks for falls inside the key, which is why the key is the whole
  line rather than the vulnerable range. An override already under the same
  key, or the bare name, is raised instead.
- An edit that does not resolve, or does not clear its advisory, is dropped,
  and the advisory is reported as not cleared.

The pull request carries `package.json` and `pnpm-lock.yaml`.

### dependency-fix in an npm repository

A repository whose only lock is `package-lock.json` is fixed by
`scripts/fix-vulnerable-npm-deps.py`, against the same osv-scanner audit
(it reuses the pnpm script's), in two passes:

- **Re-lock.** Each flagged package is moved with
  `npm update <name> --package-lock-only`: every copy goes to the newest
  release its dependents' ranges allow, and nothing else in the lock moves.
  Most advisories end here, with `package.json` untouched.
- **Raise.** What the re-lock leaves flagged gets the pnpm script's edit in
  npm's form: a direct dependency's range raised to the fixed version, or an
  `overrides` entry for the release line, `"name@7": "^7.8.6"`, re-resolved
  with `npm install --package-lock-only`. An edit that does not resolve, or
  does not clear its advisory, is dropped and reported, and the job fails.

It runs with npm 11, which the job installs over Node 22's npm 10: npm 10
drops the `libc` fields of platform packages from any lock it rewrites,
and the script refuses to run on it. The pull request carries
`package.json` and `package-lock.json`.

CI installs with npm 10, though, and the two do not always apply an override
alike, so the script tries each edit with CI's npm (`npm ci --dry-run`)
before keeping it. An override it refuses is retried under the bare package
name (`"name": "^7.8.6"`) when no other release line of the package is
locked. If that is refused too, or CI's npm refuses the finished lock, no
pull request is opened for it: the report says why, and the job fails.

### Dispatched on a failed audit

The schedule is the backstop. A build that fails the dependency audit
(security.yml's `Audit …` or `Check …` step, on a finding) in any fleet
repository is seen by api-kaianolevine-com through the org's `workflow_run`
webhook, which dispatches `dependency-fix.yml` with `repository` set within
minutes, on any branch's failure, for any repository with one of the three
locks on `dev`. A failure before the audit ran (the scanner would not
install) is re-run instead. Nothing in the failing repository or in the
security stage dispatches it.

### commons-update

common-python-utils (`miniapppolis-common-utils`) and identity
(`miniapppolis-identity`) call `commons-update.yml` from their `ci.yml`, as
a `commons-update` job after `publish`, with the package and the version
the pipeline released (see Publishing a Python library). The rollout is a
job of the release's own run, so that run shows the publish and the bump
pull requests together. Its scripts are this repository's at the
workflow's commit, through the `fleet-scripts` action. There is no
schedule: Dependabot's daily check for these two packages is what this
replaces.

For that package and version it:

1. **Waits for PyPI.** `uv publish` returns when the upload is accepted;
   the simple index uv reads can lag it. The run polls the index until it
   lists a file for the version, for up to 15 minutes, and fails if it never
   does. Without a version (by hand), it takes PyPI's latest.
2. **Finds the consumers**: repositories whose `dev` uv.lock resolves the
   package from PyPI. A library locks itself as an editable source, so it is
   never its own consumer.
3. **Bumps each one** with `uv lock --upgrade-package <package>==<version>`
   — that package only — then `uv lock --check`. The pull request is
   `fix(deps): bump <package> to <version>`, so the consumer cuts a patch
   release, as it did under Dependabot.

What it will not do, by design:

- **Propose a lock uv rewrote beyond the package.** Packages the new release
  adds, drops or moves within its own ranges are expected and listed in the
  pull request. A change to the lock's header, or to another package's
  markers or sources at an unchanged version, fails the job instead. That is
  a different uv writing the lock differently, and belongs in its own
  commit, not inside a dependency bump.
- **Cross a declared range.** A release a consumer's ranges exclude — a new
  major against `<6` — does not resolve. The job warns and opens nothing;
  widening the range is a person's change.
- **Go backwards.** A repository already at the version or past it gets
  nothing, and a leftover pull request from an older release is closed. A
  run for an older release never overwrites a branch that already carries a
  newer one, and one concurrency group per package and repository keeps two
  quick releases from racing on the same branch.

A rollout that failed is re-run from the library's release run (its
`commons-update` job). By hand, from the Actions tab here: pick the
package, and optionally a version and one repository.

### What both need

- The **promote App**, installed on every fleet repository with Contents
  and Pull requests read and write. The pull requests are opened and
  pushed as the App because a push made with `GITHUB_TOKEN` starts no
  workflows, so the pull request would never get the CI automerge waits on.
- The org secrets `PROMOTE_APP_CLIENT_ID` and `PROMOTE_APP_PRIVATE_KEY`,
  written by Doppler's GitHub sync and visible to every repository.

A new consumer needs nothing added to it: it is covered once the App is
installed on it and its `dev` lock resolves the package.

## Versioning

Consumers pin a major — `evaluate.yml@v4`, `security.yml@v2` — and that tag
moves. semantic-release cuts `v3.0.1` from the commit messages, and
`scripts/move-major-tag.sh` runs as its `successCmd` to force-push `v3` onto
it (the work is the release action's `move-major-tag.sh`, which the action
also runs when a re-run finds a release whose major tag never moved). A run
with no releasable commits never reaches that script, so the major tag
correctly stays put.

| Tag | Contains |
|---|---|
| `v1` | `security.yml` only, before the osv-scanner swap |
| `v2` | `security.yml` before the GitHub advisory pass |
| `v3` | `security.yml` with the GitHub advisory pass, plus `evaluate.yml`, `python-test.yml` and `lambda-deploy.yml`, then the canonical pipeline. No longer moves |
| `v4` | The managed pipeline: v3's, with the agent, reviewer and dev fixer required on every repository ("A managed pipeline"). Moves with each release |

`v2` no longer moves, so its `security.yml` lacks the GitHub advisory pass
(see "Advisory sources"). `v3` stops moving too: a repository still on it
keeps working, without the managed pipeline's requirement or any later fix.

### Why this is automated rather than documented

It used to be a step in a person's head: cut the change, then remember to
retag. On 2026-09-13 that step was missed three times in one afternoon.
Every time, consumers kept resolving the previous file, and every time the
symptom was a CI failure that read as a bug in the workflow — a stale caller
and a current one produce identical output, so there was nothing in a log to
say which had run.

Two things came out of that. The retag is now part of the release rather
than a thing to remember, and the job announces its own version on its first
line so a stale caller is visible rather than inferred.

`CHANGELOG.md` is how a consumer finds out what moved under them. Entries
above the `v3 — 2026-09-13` heading are generated by semantic-release;
everything below it was maintained by hand, before this repo had a release
job at all.

## Conformance

This repo is registered in `ecosystem-standards/ecosystem.yaml` as type
`shared-workflows`, so the steps above are evaluated in their own right —
once, rather than once per consumer. That is what makes the delegation
escape hatch honest: a repo that calls this workflow is not skipping the
check, it is pointing at a copy that is itself checked.
