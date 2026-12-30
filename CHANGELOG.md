## [4.9.1](https://github.com/mini-app-polis/.github/compare/v4.9.0...v4.9.1) (2026-12-30)

### Bug Fixes

* **required:** run the deploy freeze from its own shared workflow ([8224e52](https://github.com/mini-app-polis/.github/commit/8224e525e88c1e9cdde2c6c1ab4801ea1214937a))

# [4.9.0](https://github.com/mini-app-polis/.github/compare/v4.8.0...v4.9.0) (2026-12-30)

### Bug Fixes

* **review:** address the review's findings on [#119](https://github.com/mini-app-polis/.github/issues/119) ([a722ab3](https://github.com/mini-app-polis/.github/commit/a722ab37a6e261b2810ef2b6f5de14aa76dd095a))
* **review:** review a docs-only push while a thread is open ([2d0fe1d](https://github.com/mini-app-polis/.github/commit/2d0fe1db653efc9cecf64d42e08ab6b1750e21d6))

### Features

* **required:** hold merges to main while an event is on ([162d2f3](https://github.com/mini-app-polis/.github/commit/162d2f3fbcdfae4020fb5712573cd95fc7fcde02))

# [4.8.0](https://github.com/mini-app-polis/.github/compare/v4.7.6...v4.8.0) (2026-12-30)

### Features

* **evaluate:** let the evaluation's own repositories release when it gives no answer ([da73e67](https://github.com/mini-app-polis/.github/commit/da73e676fd8a0541779debf2cba5966bfc1f20cf))

## [4.7.6](https://github.com/mini-app-polis/.github/compare/v4.7.5...v4.7.6) (2026-12-29)

### Bug Fixes

* **agent:** keep write credentials out of the job that runs agent code ([1a51102](https://github.com/mini-app-polis/.github/commit/1a511027a4903fca3bd037e8b87de8ebf89adc31))

## [4.7.5](https://github.com/mini-app-polis/.github/compare/v4.7.4...v4.7.5) (2026-12-28)

## [4.7.4](https://github.com/mini-app-polis/.github/compare/v4.7.3...v4.7.4) (2026-12-25)

### Bug Fixes

* **review:** accept findings that only ask to confirm a working design instead of holding the promote ([cd31995](https://github.com/mini-app-polis/.github/commit/cd3199514cf4e0f07a2f8f061e393b5092df7aa4))

## [4.7.3](https://github.com/mini-app-polis/.github/compare/v4.7.2...v4.7.3) (2026-12-24)

### Bug Fixes

* **lambda-zip:** install from the lockfile's own links, not PyPI's index ([2336674](https://github.com/mini-app-polis/.github/commit/23366740816d7f53a331a3ede95acfe6b439a7f8))

## [4.7.2](https://github.com/mini-app-polis/.github/compare/v4.7.1...v4.7.2) (2026-12-24)

### Bug Fixes

* **commons-update:** retry a re-lock that reads as a range conflict ([b449c8e](https://github.com/mini-app-polis/.github/commit/b449c8e8ed8c944042e5188778ad8e148e193efb))

## [4.7.1](https://github.com/mini-app-polis/.github/compare/v4.7.0...v4.7.1) (2026-12-24)

### Bug Fixes

* **integration:** use each shard's newest result, so re-running failed jobs works ([2581c41](https://github.com/mini-app-polis/.github/commit/2581c4192093fc74476c89171c1a777b6eb6af56))
* **review:** format the reviewer's fix before it is pushed ([138f761](https://github.com/mini-app-polis/.github/commit/138f7613cd79cea535f24e7955f0b9c7d3b90d54))

# [4.7.0](https://github.com/mini-app-polis/.github/compare/v4.6.0...v4.7.0) (2026-12-23)

### Features

* **codebase-review:** review the whole ecosystem at the end of each cycle ([42b2a03](https://github.com/mini-app-polis/.github/commit/42b2a03e3e4bc159594db3b362ef8303dbeabdae))

# [4.6.0](https://github.com/mini-app-polis/.github/compare/v4.5.1...v4.6.0) (2026-12-23)

### Bug Fixes

* **codebase-review:** check verdicts against their result and look in infra and the shared library ([13b3422](https://github.com/mini-app-polis/.github/commit/13b34226aee10474682112c94b6e8ed94c51d3ee))
* **review:** address the review's findings on [#104](https://github.com/mini-app-polis/.github/issues/104) ([e3eb5af](https://github.com/mini-app-polis/.github/commit/e3eb5aff8ee77e5daf208ff1a495baf117210257))
* **review:** address the review's findings on [#104](https://github.com/mini-app-polis/.github/issues/104) ([4197483](https://github.com/mini-app-polis/.github/commit/4197483d863be33260b8425953a9e50b65bbec53))

### Features

* **codebase-review:** review the repositories longest unreviewed, monthly ([74396a8](https://github.com/mini-app-polis/.github/commit/74396a8fe4a7fa99b64017e8da5140caa65d5df4))

## [4.5.1](https://github.com/mini-app-polis/.github/compare/v4.5.0...v4.5.1) (2026-12-23)

### Bug Fixes

* **codebase-review:** never pay twice for a review that could not be filed ([85a1c50](https://github.com/mini-app-polis/.github/commit/85a1c5083fd643fe3d25834bcd2cbf222cf0d4a6))

# [4.5.0](https://github.com/mini-app-polis/.github/compare/v4.4.1...v4.5.0) (2026-12-23)

### Features

* **codebase-review:** review one repository against its goal, on request ([906d65b](https://github.com/mini-app-polis/.github/commit/906d65b827c2ae06ff0f8a0e6b8ec5ede123d0b4))

## [4.4.1](https://github.com/mini-app-polis/.github/compare/v4.4.0...v4.4.1) (2026-12-23)

### Bug Fixes

* **review:** address the review's findings on [#100](https://github.com/mini-app-polis/.github/issues/100) ([df1dcb4](https://github.com/mini-app-polis/.github/commit/df1dcb4e89410109dfcb2fbccd8840cc3cf8f542))
* **review:** fix open threads an earlier run left unanswered ([bf54f7e](https://github.com/mini-app-polis/.github/commit/bf54f7e233bc16d1d89d0f5ac0154e2318dc1f6d))

# [4.4.0](https://github.com/mini-app-polis/.github/compare/v4.3.0...v4.4.0) (2026-12-23)

### Features

* **review:** answer every finding in the review run and hold the promote on open ones ([bd87bb0](https://github.com/mini-app-polis/.github/commit/bd87bb037d135f2938421c57a8f74c794b55cbba))

# [4.3.0](https://github.com/mini-app-polis/.github/compare/v4.2.0...v4.3.0) (2026-12-23)

### Bug Fixes

* **deps:** open an npm dependency fix only when CI's npm can install it ([bd2325f](https://github.com/mini-app-polis/.github/commit/bd2325fc5cae23934bae322664f3d63485d46fee))

### Features

* **review:** report a finished check once a promote's review is over ([292fe1d](https://github.com/mini-app-polis/.github/commit/292fe1d234b2a4f83373a685e600611d9c494857))

# [4.2.0](https://github.com/mini-app-polis/.github/compare/v4.1.2...v4.2.0) (2026-12-23)

### Features

* **review:** post only findings that ask for a change or a decision ([925d4f3](https://github.com/mini-app-polis/.github/commit/925d4f38320d6fc680e2527658814329a1ef4d9f))

## [4.1.2](https://github.com/mini-app-polis/.github/compare/v4.1.1...v4.1.2) (2026-12-21)

### Bug Fixes

* **release:** cut a patch release for ci commits, so workflow changes reach the major tag ([0328a61](https://github.com/mini-app-polis/.github/commit/0328a6147504901e6528afc6d5e22b7e32c81dcb))

## [4.1.1](https://github.com/mini-app-polis/.github/compare/v4.1.0...v4.1.1) (2026-12-21)

### Bug Fixes

* **release:** move the release tooling to semantic-release 26 on Node 26 ([bbd7854](https://github.com/mini-app-polis/.github/commit/bbd785443cc3b616a40a3f12ecc51644bf746c4e))

# [4.1.0](https://github.com/mini-app-polis/.github/compare/v4.0.0...v4.1.0) (2026-12-20)


### Features

* **review:** settle earlier review threads the change has addressed ([b106e50](https://github.com/mini-app-polis/.github/commit/b106e507020764f28ce4ee7a2af82d2bef2300a9))

# [4.0.0](https://github.com/mini-app-polis/.github/compare/v3.64.0...v4.0.0) (2026-12-19)


### Features

* v4, the managed pipeline ([01ab866](https://github.com/mini-app-polis/.github/commit/01ab866d80113d2abd1878c0de656ecadf1a7421))


### BREAKING CHANGES

* every repository on the pipeline gets the agent, the reviewer and the dev fixer, and a run missing a secret they need fails in the new managed job instead of skipping them.

# [3.64.0](https://github.com/mini-app-polis/.github/compare/v3.63.0...v3.64.0) (2026-12-19)


### Features

* **fix:** fix a failed dev push in the same run, as a pull request into dev ([da2a63f](https://github.com/mini-app-polis/.github/commit/da2a63f67566be2d665bac3ce2263836b4cc777b))

# [3.63.0](https://github.com/mini-app-polis/.github/compare/v3.62.0...v3.63.0) (2026-12-19)


### Bug Fixes

* **review:** WARN and INFO go in the review body and hold nothing; only ERROR findings are threads ([2806f7c](https://github.com/mini-app-polis/.github/commit/2806f7c0384c229c971478253a3119f561e47e53))


### Features

* **review:** fix the review's ERROR findings in the same run, as a pull request into dev ([d05c74c](https://github.com/mini-app-polis/.github/commit/d05c74c9a876326733de8bfc266d2a8695bd208b))

# [3.62.0](https://github.com/mini-app-polis/.github/compare/v3.61.0...v3.62.0) (2026-12-19)


### Features

* **agent:** repair a failing change until the stage passes or the task's budget is spent ([f6b1480](https://github.com/mini-app-polis/.github/commit/f6b14806c60cef76a3b7d9808692f4d64b85b68b))

# [3.61.0](https://github.com/mini-app-polis/.github/compare/v3.60.0...v3.61.0) (2026-12-18)


### Features

* **review:** only ERROR threads hold the promote; WARN threads post resolved, and empty suggestions are dropped ([4ac60dc](https://github.com/mini-app-polis/.github/commit/4ac60dc552152dce9d421c7c2ed6d5e0eeff4bc1))
* **review:** review promotes only, post every finding as a thread that holds the promote, and open agent pull requests ready for review ([9b5c07c](https://github.com/mini-app-polis/.github/commit/9b5c07c580707027220077cba3a83de23bead779))

# [3.60.0](https://github.com/mini-app-polis/.github/compare/v3.59.0...v3.60.0) (2026-12-18)


### Features

* **pipeline:** trade GitHub OIDC for a Doppler token in terraform-infra with doppler-identity ([06fbd0d](https://github.com/mini-app-polis/.github/commit/06fbd0db47e14aa4ceee1cb1f4f3dc51f15162c9))

# [3.59.0](https://github.com/mini-app-polis/.github/compare/v3.58.0...v3.59.0) (2026-12-18)


### Features

* **python-checks:** refuse a fleet library taken from git on main, so a consumer's dev can test an unreleased library commit ([78b0a66](https://github.com/mini-app-polis/.github/commit/78b0a6603f357f3c4d03846807a0fc4bdf1b3931))

# [3.58.0](https://github.com/mini-app-polis/.github/compare/v3.57.0...v3.58.0) (2026-12-17)


### Bug Fixes

* **release-check:** keep the self-test's planned failure green, as verify does ([0bc52a6](https://github.com/mini-app-polis/.github/commit/0bc52a6237d72ab87369430af5998571013f94da))
* **workflow-checks:** let actionlint read the release-check stage's $/ references ([8bf30c8](https://github.com/mini-app-polis/.github/commit/8bf30c8b4c6b9b4491614aa3c6c82a06f6b64165))


### Features

* **pipeline:** add a development release-check stage for python-service ([f1ad041](https://github.com/mini-app-polis/.github/commit/f1ad041e91dfd34c1b3090b41e58ff91d215372a))

# [3.57.0](https://github.com/mini-app-polis/.github/compare/v3.56.4...v3.57.0) (2026-12-16)


### Features

* **dependency-fix:** re-lock vulnerable packages in npm repositories ([299dc9f](https://github.com/mini-app-polis/.github/commit/299dc9f86937220063c4e96972bc417ad0431b6c))

## [3.56.4](https://github.com/mini-app-polis/.github/compare/v3.56.3...v3.56.4) (2026-12-16)


### Bug Fixes

* **deps:** bump semver to 7.8.6 in the release tooling for GHSA-rfgr-cjwv-66j6 ([7afbd60](https://github.com/mini-app-polis/.github/commit/7afbd6047a277fc3d2e0050c19cb7225cfb9aa3a))
* **release:** finish an earlier untagged release before cutting the next, instead of refusing every later release ([712ec88](https://github.com/mini-app-polis/.github/commit/712ec88e6f391f5f8620edec2c3c3a820dad0665))
* **release:** keep setup-node at v7.2.0 from main ([85a3cd9](https://github.com/mini-app-polis/.github/commit/85a3cd96a5dd56985b6330940d3eda7628e70eca))

## [3.56.3](https://github.com/mini-app-polis/.github/compare/v3.56.2...v3.56.3) (2026-12-15)


### Bug Fixes

* **review:** force post_review, falling back to auto for models that refuse a forced tool call ([49dd486](https://github.com/mini-app-polis/.github/commit/49dd48626ede070d8c32967373fb306571472203))

## [3.56.2](https://github.com/mini-app-polis/.github/compare/v3.56.1...v3.56.2) (2026-12-15)


### Bug Fixes

* **review:** use auto tool_choice; review models refuse a forced tool call ([d6ac0ab](https://github.com/mini-app-polis/.github/commit/d6ac0ab2fbd55d2b8979fc3983fa3f6168b8065d))

## [3.56.1](https://github.com/mini-app-polis/.github/compare/v3.56.0...v3.56.1) (2026-12-14)


### Bug Fixes

* **review:** read the standards from the catalog envelope and ask for commit suggestions ([725598c](https://github.com/mini-app-polis/.github/commit/725598c18fd87350a3325e550d8891fd17fa8a9a))

# [3.56.0](https://github.com/mini-app-polis/.github/compare/v3.55.0...v3.56.0) (2026-12-14)


### Features

* **agent:** read the repair budget from the organization's AGENT_REPAIR_BUDGET_USD ([e82ed9e](https://github.com/mini-app-polis/.github/commit/e82ed9e70a900d4ca0d7af82110eaa12064cd69f))

# [3.55.0](https://github.com/mini-app-polis/.github/compare/v3.54.0...v3.55.0) (2026-12-14)


### Features

* **review:** answer the owner's /reviewer chat and commands on agent and promote pull requests ([5cbb01c](https://github.com/mini-app-polis/.github/commit/5cbb01c119c1620781346eb7327f60558100f92e))
* **review:** harvest review threads and session corrections into candidate coding standards monthly ([0b9bb56](https://github.com/mini-app-polis/.github/commit/0b9bb5655e86d83a5351c226b038d2b6808e925e))

# [3.54.0](https://github.com/mini-app-polis/.github/compare/v3.53.0...v3.54.0) (2026-12-14)


### Bug Fixes

* **review:** name the reviewer in its User-Agent so the API's edge accepts it ([172b8ea](https://github.com/mini-app-polis/.github/commit/172b8ead0710bcdb4af2dfc3af8522ad767572a1))


### Features

* **review:** review agent and promote pull requests with one capped model call ([a832470](https://github.com/mini-app-polis/.github/commit/a8324707420913d04e5aa7fc81f482176a231158))

# [3.53.0](https://github.com/mini-app-polis/.github/compare/v3.52.0...v3.53.0) (2026-12-14)


### Features

* **agent:** carry the task's Done when and Constraints in agent pull request bodies ([bc5e8d8](https://github.com/mini-app-polis/.github/commit/bc5e8d8a97594f955348d3e26a1aa6a67cfa5586))

# [3.52.0](https://github.com/mini-app-polis/.github/compare/v3.51.2...v3.52.0) (2026-12-12)


### Bug Fixes

* **pipeline:** pass the shard count to the integration stage's plan step ([2c271fb](https://github.com/mini-app-polis/.github/commit/2c271fbe7c827c1f017e63d950fea5a8210adfe0))
* **self-test:** keep the sharded api-service entry out of the plain entry's concurrency groups ([f81eab0](https://github.com/mini-app-polis/.github/commit/f81eab056b6f95dff788d9bf0cefad97d445b56d))


### Features

* **pipeline:** leave the promote pull request's stages to the dev push run on the same commit ([4ecb2f9](https://github.com/mini-app-polis/.github/commit/4ecb2f91b0cbda464db31aee723f68dfb35f3c52))
* **pipeline:** let a repository shard its integration stage across parallel jobs ([d0f133a](https://github.com/mini-app-polis/.github/commit/d0f133af14383f29b4adb04cee020ecf8dab054b))
* **pipeline:** skip the test stages on main when dev already tested the tree ([43268e5](https://github.com/mini-app-polis/.github/commit/43268e5cf3eb0804c46c437779c8bbeb5e22aaaf))
* **pipeline:** start build and evaluate-pre beside the test stages ([d7c52c8](https://github.com/mini-app-polis/.github/commit/d7c52c81d903ff7b82de534929bbcd9105de1682))

## [3.51.2](https://github.com/mini-app-polis/.github/compare/v3.51.1...v3.51.2) (2026-12-10)


### Bug Fixes

* **test:** revert the note when every stage passed ([44c38cd](https://github.com/mini-app-polis/.github/commit/44c38cdd62d8a1e6174bdf607c83c156cc1f70c1))

## [3.51.1](https://github.com/mini-app-polis/.github/compare/v3.51.0...v3.51.1) (2026-12-10)


### Bug Fixes

* **test:** note when every stage passed ([35e76dd](https://github.com/mini-app-polis/.github/commit/35e76ddc6faf86f0121fc8800cb14fd151516e74))

# [3.51.0](https://github.com/mini-app-polis/.github/compare/v3.50.0...v3.51.0) (2026-12-10)


### Features

* **evaluate:** evaluate the promote pull request's head commit before merge ([7d8aef5](https://github.com/mini-app-polis/.github/commit/7d8aef5db5c343007d68fe20218352f1fbe57ce3))

# [3.50.0](https://github.com/mini-app-polis/.github/compare/v3.49.0...v3.50.0) (2026-12-10)


### Features

* **commons-update:** roll a library release out from the library's own release run, and detect the language in a shared workflow ([e42477c](https://github.com/mini-app-polis/.github/commit/e42477c7e7443599ef154c145c8033d870cfa51b))
* **pipeline:** this repository calls its own pipeline, whose shared-workflows profile runs the self-test before the release ([82cee39](https://github.com/mini-app-polis/.github/commit/82cee390001becde25be9560f4bdbf0643a1bd22))

# [3.49.0](https://github.com/mini-app-polis/.github/compare/v3.48.2...v3.49.0) (2026-12-10)


### Features

* **pipeline:** every repository is on the canonical pipeline ([f651d4b](https://github.com/mini-app-polis/.github/commit/f651d4b7df82312c67d88d9e70e59dc1f365de76))

## [3.48.2](https://github.com/mini-app-polis/.github/compare/v3.48.1...v3.48.2) (2026-12-10)


### Bug Fixes

* **pipeline:** run terraform-prepare-commands in lint before validate ([0ccfd01](https://github.com/mini-app-polis/.github/commit/0ccfd013d8562a0f8df72ca5a190c051e541adb9))

## [3.48.1](https://github.com/mini-app-polis/.github/compare/v3.48.0...v3.48.1) (2026-12-09)


### Bug Fixes

* **pipeline:** stop a stalled apt mirror holding the system-packages install ([67c6b28](https://github.com/mini-app-polis/.github/commit/67c6b28b739a839e4023d5981ae78bd94268fab2))

# [3.48.0](https://github.com/mini-app-polis/.github/compare/v3.47.0...v3.48.0) (2026-12-09)


### Features

* **pipeline:** let a Python repository name system packages its tests run ([5a6768d](https://github.com/mini-app-polis/.github/commit/5a6768dcc889125474736866fc165699202dcee3))

# [3.47.0](https://github.com/mini-app-polis/.github/compare/v3.46.1...v3.47.0) (2026-12-09)


### Bug Fixes

* **ci:** grant the self-test pull-requests read, which the terraform plan stage asks for ([38372ba](https://github.com/mini-app-polis/.github/commit/38372ba3a95f89f782ffe7414ebfc3c9f4ac3294))
* **pipeline:** give a catalog's lint the whole history, as its fetch-depth meant to ([21b874f](https://github.com/mini-app-polis/.github/commit/21b874f990cb7a9eeaafbe2c70a63181ccc514d3))


### Features

* **pipeline:** add the catalog profile, whose test stages are the repository's own commands ([45849ca](https://github.com/mini-app-polis/.github/commit/45849ca0e61dbd824c2fb766c32823f08f82be72))
* **pipeline:** add the railway-cron profile for an image that runs as Railway cron services ([a702289](https://github.com/mini-app-polis/.github/commit/a7022895c968ffc322ab7f819ff2723e39c348e1))
* **pipeline:** build, deploy and verify several Lambda functions from one python-service ([251349e](https://github.com/mini-app-polis/.github/commit/251349e7a90d7342c1b9a01387f34d0bf4029a8b))
* **pipeline:** carry an astro-site's Cloudflare Pages Functions in its site bundle ([bd0c4b7](https://github.com/mini-app-polis/.github/commit/bd0c4b7d4417b7dec69f073d10336f14a56c20a9))
* **pipeline:** plan and apply terraform-infra in the pipeline, with its further roots and a post-apply evaluation ([03916cf](https://github.com/mini-app-polis/.github/commit/03916cf3de97fa6a68004518c09f783f678a506b))
* **pipeline:** publish a python-library release to PyPI through the pypi-publish action ([5289dfd](https://github.com/mini-app-polis/.github/commit/5289dfd14117583542a20708445a596726751f40))
* **pipeline:** run a repository's own contract suite in the contract stage ([527c04b](https://github.com/mini-app-polis/.github/commit/527c04bf6fa604983caecd5c64819ff9179ec460))

## [3.46.1](https://github.com/mini-app-polis/.github/compare/v3.46.0...v3.46.1) (2026-12-07)


### Bug Fixes

* **pipeline:** build and deploy a release with its own version, not the one before ([8c3ecfc](https://github.com/mini-app-polis/.github/commit/8c3ecfcfa9a1f95c0cc94391425d9b8458111964))

# [3.46.0](https://github.com/mini-app-polis/.github/compare/v3.45.0...v3.46.0) (2026-12-02)


### Features

* **pipeline:** put website-astro-software, website-astro-wcs and website-astro-wcsmn on the pipeline ([be79c0e](https://github.com/mini-app-polis/.github/commit/be79c0e644633b733f3736c9e41a7440f45d432d))

# [3.45.0](https://github.com/mini-app-polis/.github/compare/v3.44.0...v3.45.0) (2026-12-02)


### Features

* **pipeline:** put evaluator-cog, rotator-cog, task-manager-cog, task-refiner-cog, transcription-cog and wiki-curator-cog on the pipeline ([6db2505](https://github.com/mini-app-polis/.github/commit/6db25056e74ae9a07180dd40cca6a71d4dbbd7c1))

# [3.44.0](https://github.com/mini-app-polis/.github/compare/v3.43.0...v3.44.0) (2026-12-02)


### Features

* **pipeline:** expose published, version and deployed as pipeline.yml outputs, for a caller's jobs after the pipeline ([8105a77](https://github.com/mini-app-polis/.github/commit/8105a77284a837c608a15ff45611b64290658b04))

# [3.43.0](https://github.com/mini-app-polis/.github/compare/v3.42.0...v3.43.0) (2026-12-02)


### Features

* **pipeline:** put api-deejaytools, api-kaianolevine-com and deejaytools-com on the pipeline as canaries, one per deploy target ([d423a7d](https://github.com/mini-app-polis/.github/commit/d423a7d9809fa2276ba5201029e5c9e612bbac50))

# [3.42.0](https://github.com/mini-app-polis/.github/compare/v3.41.0...v3.42.0) (2026-12-02)


### Bug Fixes

* **deploy:** let actionlint accept the deploy stage's $/ reference to the railway-cli action ([e5eb0f8](https://github.com/mini-app-polis/.github/commit/e5eb0f8e77db3ece30aff11c0e23fe1eda56167f))


### Features

* **deploy:** deploy an api-service by uploading its commit to Railway, which builds it, since pulling a private GHCR image needs Railway Pro ([c9b3718](https://github.com/mini-app-polis/.github/commit/c9b37180d602d06b87d874e077ddc366350aa0c9))

# [3.41.0](https://github.com/mini-app-polis/.github/compare/v3.40.0...v3.41.0) (2026-12-01)


### Features

* **pipeline:** per-environment site build values, integration-commands, SOURCE_COMMIT for image builds, and a unit stage that leaves testpaths' integration suite out ([a133dfa](https://github.com/mini-app-polis/.github/commit/a133dfaf8d80e8ef0139d4ab1a9e26479e551f24))

# [3.40.0](https://github.com/mini-app-polis/.github/compare/v3.39.1...v3.40.0) (2026-12-01)


### Features

* **pipeline:** add pipeline.yml, the one workflow a repository calls, and skip a Lambda's development deploy and verify when it has no development function ([1a94583](https://github.com/mini-app-polis/.github/commit/1a945832eb64f919c1cee8c01831c0b5df18db41))

## [3.39.1](https://github.com/mini-app-polis/.github/compare/v3.39.0...v3.39.1) (2026-12-01)


### Bug Fixes

* **required:** call security.yml from .github by name, since a ruleset workflow resolves $/ to the target repository ([f44b9bf](https://github.com/mini-app-polis/.github/commit/f44b9bf8c87ced95e046f360bb0e5d4b752a3fd7))

# [3.39.0](https://github.com/mini-app-polis/.github/compare/v3.38.2...v3.39.0) (2026-12-01)


### Bug Fixes

* **build:** read a dynamic Python version from the file hatch's version path names ([77c61c8](https://github.com/mini-app-polis/.github/commit/77c61c8b5772b121dd8c341b72c73c272bf033a3))
* **deploy-tooling:** override ws to 8.23 under wrangler for GHSA-37g9-w4hg-h9qr ([3481651](https://github.com/mini-app-polis/.github/commit/34816511e58e907f977d1fce7b76eb58ce678e06))
* **deploy-tooling:** override ws to 8.23 under wrangler for GHSA-37g9-w4hg-h9qr ([e861346](https://github.com/mini-app-polis/.github/commit/e861346d912b9dbc5118d5ecd47f40e7d1a08776))


### Features

* **pipeline:** list watcher-cog in on_pipeline as the canary moves onto the canonical pipeline ([f0ae7b4](https://github.com/mini-app-polis/.github/commit/f0ae7b44f97e35c709f3c6958d30cc1be579730f))

# [3.33.0](https://github.com/mini-app-polis/.github/compare/v3.32.1...v3.33.0) (2026-11-18)


### Bug Fixes

* **pipeline:** run the build stage's first step before the fixture is checked out ([1c091b3](https://github.com/mini-app-polis/.github/commit/1c091b320f8c8bb6f5840d7540b4e1a6464ea95c))


### Features

* **pipeline:** add the build stage, one sealed artifact and SBOM per profile ([6f1932d](https://github.com/mini-app-polis/.github/commit/6f1932d89f626dd3ebe200486fa83358f8b85ff5))

## [3.32.1](https://github.com/mini-app-polis/.github/compare/v3.32.0...v3.32.1) (2026-11-18)


### Bug Fixes

* **commons-update:** refresh the package's index when re-locking ([05b2e2a](https://github.com/mini-app-polis/.github/commit/05b2e2a37a34ec4a99a28acce0d390d82626cc08))

# [3.32.0](https://github.com/mini-app-polis/.github/compare/v3.31.2...v3.32.0) (2026-11-18)


### Features

* **pipeline:** add the test stages as one reusable workflow with a test gate ([f88ee07](https://github.com/mini-app-polis/.github/commit/f88ee07d31ca02bd14c0df0c788d959e145c7d4b))

## [3.31.2](https://github.com/mini-app-polis/.github/compare/v3.31.1...v3.31.2) (2026-11-18)


### Bug Fixes

* **release:** ask the App only for the permissions it holds ([666187e](https://github.com/mini-app-polis/.github/commit/666187ee575b45ed6a6570ce7c45bb9da03a75eb))

## [3.31.1](https://github.com/mini-app-polis/.github/compare/v3.31.0...v3.31.1) (2026-11-17)


### Bug Fixes

* **security:** except picomatch GHSA-fc5q-39xc-vjpf in the release tooling until a fix is published ([569aef5](https://github.com/mini-app-polis/.github/commit/569aef5e9557264fd8785aabc74acb45dbd5304c))

# [3.31.0](https://github.com/mini-app-polis/.github/compare/v3.30.0...v3.31.0) (2026-11-15)


### Features

* **agent:** answer each Done when item and report the answers with the result ([5172bfa](https://github.com/mini-app-polis/.github/commit/5172bfac01adcac2bd45e3a5e9ee8bd195afc143))

# [3.30.0](https://github.com/mini-app-polis/.github/compare/v3.29.3...v3.30.0) (2026-11-15)


### Features

* **agent:** start Postgres for a caller's tests on request, and never commit coverage data ([fa27bc0](https://github.com/mini-app-polis/.github/commit/fa27bc0eac2c822d1553a8eed59b0f38c3b8a230))

## [3.29.3](https://github.com/mini-app-polis/.github/compare/v3.29.2...v3.29.3) (2026-11-08)


### Bug Fixes

* **dependency-fix:** cache the pinned osv-scanner binary, as security.yml does ([166dfa9](https://github.com/mini-app-polis/.github/commit/166dfa9a5dd3b61e3241b14da65f35231b892df0))

## [3.29.2](https://github.com/mini-app-polis/.github/compare/v3.29.1...v3.29.2) (2026-11-08)


### Bug Fixes

* **security:** cache the pinned gitleaks, osv-scanner and syft binaries so a GitHub release-asset outage only fails a cold-cache run ([a293d59](https://github.com/mini-app-polis/.github/commit/a293d597ca41ba9136f1ddfc6816a31e4e566ff6))

## [3.29.1](https://github.com/mini-app-polis/.github/compare/v3.29.0...v3.29.1) (2026-11-08)


### Bug Fixes

* **semantic-release:** retry a push GitHub fails transiently, so a release is never left half-finished ([02d497f](https://github.com/mini-app-polis/.github/commit/02d497f46e0a879fbc8f373b7a473534e0810f54))

# [3.29.0](https://github.com/mini-app-polis/.github/compare/v3.28.0...v3.29.0) (2026-11-08)


### Features

* default the shared workflows to Python 3.14 ([1473704](https://github.com/mini-app-polis/.github/commit/14737043fdcbb02f20e54ba513a3f9eaa2f92ab6))

# [3.28.0](https://github.com/mini-app-polis/.github/compare/v3.27.0...v3.28.0) (2026-11-08)


### Features

* support Python 3.14 in Lambda deploys, the dependency audit and agent checks ([7969b14](https://github.com/mini-app-polis/.github/commit/7969b14783729272ff81f39edcbd0b79aa50d0ea))

# [3.27.0](https://github.com/mini-app-polis/.github/compare/v3.26.0...v3.27.0) (2026-11-06)


### Features

* **agent:** gate the pull request on CI's test stage, shared with python-test through one action ([191923e](https://github.com/mini-app-polis/.github/commit/191923ec192bf4ab8df10c5750b20212df939d39))

# [3.26.0](https://github.com/mini-app-polis/.github/compare/v3.25.1...v3.26.0) (2026-11-06)


### Features

* **agent:** run on the branch it was dispatched on, and be this repository's own caller ([c146769](https://github.com/mini-app-polis/.github/commit/c14676993682cb08e2b1c94637fef8483bfd2804))

## [3.25.1](https://github.com/mini-app-polis/.github/compare/v3.25.0...v3.25.1) (2026-11-06)


### Bug Fixes

* **agent:** regenerate facts.json before the agent's commit ([5d258f5](https://github.com/mini-app-polis/.github/commit/5d258f583c264fd437d23100e16a4dca23d7b51c))

# [3.25.0](https://github.com/mini-app-polis/.github/compare/v3.24.1...v3.25.0) (2026-11-05)


### Features

* **agent:** report an unclear task as needs_refining ([fdb5708](https://github.com/mini-app-polis/.github/commit/fdb5708951fce333b914a7f166fdda4a3ed8dc95))

## [3.24.1](https://github.com/mini-app-polis/.github/compare/v3.24.0...v3.24.1) (2026-11-05)


### Reverts

* Revert "feat(agent): report an unclear task as needs_refining" ([c11f668](https://github.com/mini-app-polis/.github/commit/c11f6686aa145789038974a90b6eee9c23637dc9))

# [3.24.0](https://github.com/mini-app-polis/.github/compare/v3.23.0...v3.24.0) (2026-11-05)


### Features

* **agent:** report an unclear task as needs_refining ([d414a76](https://github.com/mini-app-polis/.github/commit/d414a76d826821e71418bb88c390a319bc97e391))

# [3.23.0](https://github.com/mini-app-polis/.github/compare/v3.22.0...v3.23.0) (2026-11-04)


### Features

* check facts.json in the shared python test stage ([ac040c6](https://github.com/mini-app-polis/.github/commit/ac040c638f025c94552defb0abbe337c388c1b76))

# [3.22.0](https://github.com/mini-app-polis/.github/compare/v3.21.0...v3.22.0) (2026-11-03)


### Features

* **railway:** install .railway/ with pnpm when it has a pnpm-lock.yaml, npm ci otherwise ([d965ab2](https://github.com/mini-app-polis/.github/commit/d965ab27daf00f3d8fc786a495f0bb88fe46d4f2))

# [3.21.0](https://github.com/mini-app-polis/.github/compare/v3.20.0...v3.21.0) (2026-10-31)


### Features

* **dependency-fix:** fix pnpm repositories with package.json bumps and pnpm.overrides ([0e670f6](https://github.com/mini-app-polis/.github/commit/0e670f6ae5f378614b709717ac4935b013ed0457))

# [3.20.0](https://github.com/mini-app-polis/.github/compare/v3.19.1...v3.20.0) (2026-10-30)


### Features

* **release:** shared release workflow that installs semantic-release from a committed lockfile ([d9db3e2](https://github.com/mini-app-polis/.github/commit/d9db3e2ac579d0a0aee249679588e385778223b2))
* **security:** dated, per-lockfile audit exceptions from osv-scanner.toml ([05dcf3f](https://github.com/mini-app-polis/.github/commit/05dcf3fd7c4d1bba4260c0e2c4ff2608867cbc21))

## [3.19.1](https://github.com/mini-app-polis/.github/compare/v3.19.0...v3.19.1) (2026-10-29)


### Bug Fixes

* **commons-update:** accept re-derived resolution-markers in a one-package bump ([75c010a](https://github.com/mini-app-polis/.github/commit/75c010a6ee9ced3b010e27d7d47754e09cf6c212))

# [3.19.0](https://github.com/mini-app-polis/.github/compare/v3.18.2...v3.19.0) (2026-10-28)


### Features

* **agent:** set up and allow the checks for pnpm, npm, Terraform and script repositories ([64f841e](https://github.com/mini-app-polis/.github/commit/64f841ee78a83cf29030929f9d10b291e1756455))

## [3.18.2](https://github.com/mini-app-polis/.github/compare/v3.18.1...v3.18.2) (2026-10-26)


### Bug Fixes

* give the shared workflows a read-only top-level token default ([d3ed02c](https://github.com/mini-app-polis/.github/commit/d3ed02c5b25c0027d9cfc80508530844e21be6f4))

## [3.18.1](https://github.com/mini-app-polis/.github/compare/v3.18.0...v3.18.1) (2026-10-26)


### Bug Fixes

* **agent:** run checks as single commands from the root, and log each denied tool call ([354dcc3](https://github.com/mini-app-polis/.github/commit/354dcc3842c9527ccd11c7e1808a3cd388234a15))

# [3.18.0](https://github.com/mini-app-polis/.github/compare/v3.17.0...v3.18.0) (2026-10-25)


### Features

* **security:** check locked dependencies against GitHub's advisory database ([f56eb87](https://github.com/mini-app-polis/.github/commit/f56eb87235104a20dc35f186f7f46da134523b7f))

# [3.17.0](https://github.com/mini-app-polis/.github/compare/v3.16.0...v3.17.0) (2026-10-23)


### Features

* **agent:** send an unclear task back to grooming with the agent's questions ([6c5138d](https://github.com/mini-app-polis/.github/commit/6c5138d635324cbd1d0d650e607fb808b79f3bd7))

# [3.16.0](https://github.com/mini-app-polis/.github/compare/v3.15.4...v3.16.0) (2026-10-23)


### Features

* **agent:** add the shared agent workflow ([6e3d0f1](https://github.com/mini-app-polis/.github/commit/6e3d0f149a8dea908fc9a5a2561e8e865881f917))

## [3.15.4](https://github.com/mini-app-polis/.github/compare/v3.15.3...v3.15.4) (2026-10-21)


### Bug Fixes

* **security:** leave the fleet's own libraries out of consumers' audits, and run dependency-fix per repository ([9e18713](https://github.com/mini-app-polis/.github/commit/9e18713d7b54068f651975b4efc7e843c52cd522))

## [3.15.3](https://github.com/mini-app-polis/.github/compare/v3.15.2...v3.15.3) (2026-10-21)


### Bug Fixes

* **dependency-fix:** one concurrency group per target repository ([f2fbf30](https://github.com/mini-app-polis/.github/commit/f2fbf30d7c77f9a2223723574bd24077673b04fc))

## [3.15.2](https://github.com/mini-app-polis/.github/compare/v3.15.1...v3.15.2) (2026-10-16)


### Bug Fixes

* **automerge:** wait for pending checks from outside Actions ([3b31c9b](https://github.com/mini-app-polis/.github/commit/3b31c9b37e468323307c867d44fa34a007b91c97))

## [3.15.1](https://github.com/mini-app-polis/.github/compare/v3.15.0...v3.15.1) (2026-10-16)


### Bug Fixes

* **commons-update:** wait until PyPI serves a release to ordinary clients, then settle ([afba163](https://github.com/mini-app-polis/.github/commit/afba163fb6b93d83cae55bedf8b3fdd9bccb645b))

# [3.15.0](https://github.com/mini-app-polis/.github/compare/v3.14.0...v3.15.0) (2026-10-16)


### Features

* **railway:** fail the plan on unlabelled destroys, as infra does ([37c5888](https://github.com/mini-app-polis/.github/commit/37c58881eb41101129c40cf901bb3d9f100b2a67))

# [3.14.0](https://github.com/mini-app-polis/.github/compare/v3.13.0...v3.14.0) (2026-10-16)


### Features

* **railway:** plan and apply the way infra applies Terraform ([172a200](https://github.com/mini-app-polis/.github/commit/172a200cf937cf206236dc23a958a5ed48970ad5))

# [3.13.0](https://github.com/mini-app-polis/.github/compare/v3.12.1...v3.13.0) (2026-10-16)


### Features

* **railway:** shared Railway IaC plan and apply workflows ([48ecae0](https://github.com/mini-app-polis/.github/commit/48ecae06361bb613d448d9fa1ff2b168670071d5))

## [3.12.1](https://github.com/mini-app-polis/.github/compare/v3.12.0...v3.12.1) (2026-10-12)


### Bug Fixes

* **commons-update:** use each repo's pinned uv and retry unpublished versions whatever the extras ([b7c7903](https://github.com/mini-app-polis/.github/commit/b7c7903d397d8d0a4f7cdc184ac896dabd8332f9))

# [3.12.0](https://github.com/mini-app-polis/.github/compare/v3.11.0...v3.12.0) (2026-10-08)


### Features

* **commons-update:** bump fleet consumers when a commons library is released ([e05e46b](https://github.com/mini-app-polis/.github/commit/e05e46bc6099aaeb6b8d5bdf77449933813804b0))
* **commons-update:** bump fleet consumers when a commons library is released ([41a9310](https://github.com/mini-app-polis/.github/commit/41a9310a6623727a03b68c765252bf71b8b64ee9))

# [3.11.0](https://github.com/mini-app-polis/.github/compare/v3.10.1...v3.11.0) (2026-10-04)


### Features

* evaluate-now workflow for hand-triggered fleet, repo and LLM passes ([44d4864](https://github.com/mini-app-polis/.github/commit/44d486410d1c065a38573db105ad1ba007da5ddf))

## [3.10.1](https://github.com/mini-app-polis/.github/compare/v3.10.0...v3.10.1) (2026-10-02)


### Bug Fixes

* deleting branches from automerge into dev ([fd97927](https://github.com/mini-app-polis/.github/commit/fd97927143022e901ed7d3e09d1978dd94713e01))

# [3.10.0](https://github.com/mini-app-polis/.github/compare/v3.9.0...v3.10.0) (2026-09-30)


### Features

* **dependency-fix:** re-lock vulnerable dependencies across the fleet ([e4fe4fb](https://github.com/mini-app-polis/.github/commit/e4fe4fb3aaaebef8261f4596a9809742c6336b02))

# [3.9.0](https://github.com/mini-app-polis/.github/compare/v3.8.1...v3.9.0) (2026-09-28)


### Features

* **automerge:** merge pull requests into dev once every check passes ([110994c](https://github.com/mini-app-polis/.github/commit/110994c7ed634524c4c4db15680006e18726f584))

## [3.8.1](https://github.com/mini-app-polis/.github/compare/v3.8.0...v3.8.1) (2026-09-28)


### Bug Fixes

* **promote:** open the pull request as a GitHub App so its CI runs without approval ([7bf4dba](https://github.com/mini-app-polis/.github/commit/7bf4dba3611ac0ff6fe74092ebec6e14e2a54b49))

# [3.8.0](https://github.com/mini-app-polis/.github/compare/v3.7.0...v3.8.0) (2026-09-28)


### Features

* **promote:** open a dev to main pull request on every push to dev ([f4c0efa](https://github.com/mini-app-polis/.github/commit/f4c0efa73439e21d87ea136a3a704f25105f56f4))

# [3.7.0](https://github.com/mini-app-polis/.github/compare/v3.6.0...v3.7.0) (2026-09-26)


### Features

* **lambda-deploy:** add a trigger input for scheduled functions ([bd682b5](https://github.com/mini-app-polis/.github/commit/bd682b5b4c7f1e3c0f97bd1c86c224993a039820))

# [3.6.0](https://github.com/mini-app-polis/.github/compare/v3.5.2...v3.6.0) (2026-09-23)


### Features

* **python-test:** warn when no typecheck input is passed ([cf16699](https://github.com/mini-app-polis/.github/commit/cf16699e788e5238c4838e39bb4142e7e5bbc880))

## [3.5.2](https://github.com/mini-app-polis/.github/compare/v3.5.1...v3.5.2) (2026-09-23)


### Bug Fixes

* **evaluate:** drop the monorepo-only repo-id input ([e89a372](https://github.com/mini-app-polis/.github/commit/e89a37275f71f41461529160306836544e0fc969))

## [3.5.1](https://github.com/mini-app-polis/.github/compare/v3.5.0...v3.5.1) (2026-09-22)


### Bug Fixes

* **python-test:** let terraform init record the runner's provider hash ([2d97f8d](https://github.com/mini-app-polis/.github/commit/2d97f8dd45797a9cc0aea87347db2476fa79e464))

# [3.5.0](https://github.com/mini-app-polis/.github/compare/v3.4.1...v3.5.0) (2026-09-22)


### Features

* **python-test:** terraform fmt and validate for a Lambda cog's infra ([234f1ad](https://github.com/mini-app-polis/.github/commit/234f1adf0fcb58478e188437bf6b5894c5b1e80d))

## [3.4.1](https://github.com/mini-app-polis/.github/compare/v3.4.0...v3.4.1) (2026-09-22)


### Bug Fixes

* **security:** retry pip-audit and lengthen its timeout ([9646257](https://github.com/mini-app-polis/.github/commit/96462572dc224f0e9518f8b667c9c5a2950f7957))

# [3.4.0](https://github.com/mini-app-polis/.github/compare/v3.3.1...v3.4.0) (2026-09-22)


### Bug Fixes

* **lambda-deploy:** move to the Node 24 action majors ([ea04c8a](https://github.com/mini-app-polis/.github/commit/ea04c8a94648734a971afb3369506a26b62fadc2))


### Features

* **python-test:** optional typecheck step ([8911df2](https://github.com/mini-app-polis/.github/commit/8911df2276b92ff956551e064b46d1fac4f85f98))

## [3.3.1](https://github.com/mini-app-polis/.github/compare/v3.3.0...v3.3.1) (2026-09-22)


### Bug Fixes

* **lambda-deploy:** keep dist-info in the Lambda zip ([b775f2b](https://github.com/mini-app-polis/.github/commit/b775f2b1ea72fd444c5b3f1d3a68707c1e47d375))

# [3.3.0](https://github.com/mini-app-polis/.github/compare/v3.2.0...v3.3.0) (2026-09-21)


### Features

* shared python-test and lambda-deploy workflows ([e9c3573](https://github.com/mini-app-polis/.github/commit/e9c3573d15c033e5ba1c0dbda2ba1e7634a69ac3))

# [3.2.0](https://github.com/mini-app-polis/.github/compare/v3.1.0...v3.2.0) (2026-09-16)


### Features

* **evaluate:** route fleet scope to the fan-out endpoint ([57e9e33](https://github.com/mini-app-polis/.github/commit/57e9e337b35c9991d1c52b7e6f535df3df1d9cae))

# [3.1.0](https://github.com/mini-app-polis/.github/compare/v3.0.0...v3.1.0) (2026-09-13)


### Features

* release this repo instead of remembering to ([8aff18d](https://github.com/mini-app-polis/.github/commit/8aff18da126085fcc5d8b9ce0724d178fc18a037))

# Changelog

Consumers pin a major tag, and that tag moves within its major. A change
that can fail a build which previously passed cuts a new major instead.
This file is how consumers find out what moved.

Entries are generated by semantic-release from 3.0.1 onward. Everything
from `v3 — 2026-09-13` down was written by hand, before this repo had a
release job — which is the gap that release job exists to close.

## v3 — 2026-09-13 (2)

- **`evaluate.yml` tells an edge block apart from an API refusal.** The
  first real run came back as 1,500 characters of Cloudflare challenge
  HTML in the CI log, under a `curl: (22) ... error 403` that reads like
  an authentication failure. It was neither: the request never reached
  the API. The step now branches on the status and the body shape, and
  says which of the three it was. `publish_catalog.py` in
  ecosystem-standards has carried the same distinction since the 1010
  incident; this is that lesson, applied where it was missing.
- The User-Agent now matches that script's shape — a product name, a
  version and a URL — rather than a bare token.
- **The job announces which revision of itself is running**, as
  `evaluate.yml v3` on its first line. Callers pin a major tag, so a
  caller resolving a stale copy produced output identical to one
  resolving the fix — which cost two debugging rounds before anyone
  thought to check which version had run.

  The version is a hand-maintained literal, bumped when a major tag is
  cut. The first attempt used `github.job_workflow_sha`, which the
  context reference documents as the reusable workflow's commit SHA but
  which resolves empty inside a `workflow_call` job — it reaches the
  runner as an OIDC claim rather than a context value. That shipped and
  printed `evaluate.yml @`, which is worse than printing nothing: a
  diagnostic that looks broken gets read as a broken job. The SHA is
  still appended if GitHub ever populates it.

## v3 — 2026-09-13

Additive. Nothing about `security.yml` changed, so a consumer already on
`@v2` needs no action; the tag moves to pick this up.

Cut as a new major rather than by moving `v2`. Nothing here breaks a
`security.yml` consumer — that file is byte-identical to `v2` — but
`evaluate.yml` took two fixes on the day it shipped, and a moving tag
made a stale caller indistinguishable from a current one. A fixed tag
makes the migration deliberate.

- **New: `.github/workflows/evaluate.yml`.** Asks api-kaianolevine-com to
  evaluate a repository's conformance. Called from a release job, it POSTs
  to `/v1/evaluations/runs` (or `/v1/evaluations/sweeps` with
  `scope: fleet`) and fails when the request is rejected or the API is
  unreachable. The evaluation itself runs afterwards; nothing here waits
  for findings.

  This replaces evaluator-cog's daily 09:00 cron over the whole fleet,
  which graded a release up to a day late and re-graded twelve
  repositories that had not changed. `scope: fleet` exists for the two
  releases that genuinely do invalidate everything — a new rule catalog
  and a new evaluator — and belongs to ecosystem-standards and
  evaluator-cog only.

  Requires the organisation secret `CI_VALIDATOR_API_KEY`, the
  `ci-validator` machine key. One scope, `evaluations.runs.create`: it can
  ask for work to happen and cannot write a finding.

## v2 — 2026-09-04

BREAKING for TypeScript consumers. Python consumers are unaffected — the
Python path is byte-identical — and can stay on `@v1` or move to `@v2`
whenever convenient.

Two changes, both in the Node dependency audit:

- **`pnpm audit` replaced with `osv-scanner`.** Both `pnpm audit` and
  `npm audit` POST the resolved tree to npm's advisory endpoint. That
  endpoint returned nothing — connection open, zero bytes, no error —
  across three CI runs in two repos, while the registry itself served
  package metadata in under 100ms and npm's status page reported 100%
  uptime for Security Audit. A raw `curl` reproduces it with no package
  manager involved, from two unrelated networks; the same call succeeds
  from a residential connection, so it appears specific to CI address
  space. A scanner that cannot reach its database cannot gate anything,
  and this one failed as a silent hang rather than a message.

  `osv-scanner` reads the committed lockfile and queries OSV.dev — the
  same shape as the Python path: resolve the dependency set, check it
  against a vulnerability database. SEC-003 permits the substitution
  directly: "the requirement is that the ecosystem's installed
  dependency graph is checked against a vulnerability database on every
  change, not that a particular tool does it."

- **The `moderate` severity floor is gone.** `pnpm audit --audit-level
  moderate` ignored `low` findings; `osv-scanner` has no severity filter,
  so the Node gate now fails on any known vulnerability. That aligns it
  with `pip-audit --strict`, which the Python path has always enforced —
  but a TypeScript repo that passed under v1 can fail under v2 with no
  change of its own. This is the breaking part.

Consequences worth knowing before moving a repo to `@v2`:

- The Node audit installs nothing. `osv-scanner` reads `pnpm-lock.yaml` /
  `package-lock.json` directly, so `setup-node`, `pnpm/action-setup` and
  `pnpm install --frozen-lockfile` are gone from that job. It is
  substantially faster.
- The `package-manager` input is now ignored for TypeScript. It still
  selects `uv` vs `pip` for Python.
- `upload-sarif` is disabled. The security-tab upload requires GitHub
  Advanced Security on private repos; with it enabled the upload fails
  and takes the gate down with it.
- The "no Node dependencies, skip cleanly" behaviour from v1 is
  preserved, but now as a `node-manifest` preflight job — a called
  workflow cannot carry that shell guard itself. Repos with no lockfile
  skip the audit as before.

## v1 — 2026-09-03 (3)

- The audit fails when the resolver returns zero dependencies from a repo
  that has a manifest. An empty requirements file audits cleanly and
  proves nothing; `set -e` catches a resolver that errors, not one that
  succeeds and produces nothing.

## v1 — 2026-09-03 (2)

Fixes found by the first real run.

- Action majors now match the rest of the fleet: `checkout@v6`,
  `setup-python@v6`, `setup-node@v6`, `setup-uv@v7`,
  `upload-artifact@v7`, `pnpm/action-setup@v5`. The first cut used v4/v5
  majors that still target Node 20, which GitHub now warns about on
  every job.
- The dependency audit no longer falls back to a bare `pip-audit`. With
  no `--requirement` it audits the *runner's* ambient environment and
  reports whatever GitHub ships in its image — the first run failed on
  `setuptools 79.0.1`, a package no repo here depends on. A repo with no
  `pyproject.toml` or `requirements.txt` now skips the audit with a
  message instead.
- `uv` is installed via `astral-sh/setup-uv@v7` rather than `pip install
  uv`, matching the fleet.
- Two classes of line are stripped from the resolved requirements before
  auditing, because `--strict` treats "not on PyPI" as a hard error: the
  project's own `-e .` entry, and dependencies pulled from git (the
  fleet's internal libraries, which are audited in their own repos).
  Both were fatal — every consumer would have failed on `-e .` alone.
  What is excluded is printed, so it is visible rather than silent.
- The Node branch skips cleanly when there is no `package.json`.

## v1 — 2026-09-03

Initial shared security workflow.

- `secret-scan` — gitleaks 8.28.0, installed from the pinned release
  binary rather than an action, scanning full history. Gating.
- `dependency-audit` — `pip-audit` for Python (resolving through `uv
  export` when `package-manager: uv`), `pnpm audit` / `npm audit` for
  TypeScript. Gating. No severity threshold is passed: the flag
  spellings differ between the tools and change between versions, and
  ecosystem-standards SEC-006 declares the response deadlines instead.
- `static-analysis` — semgrep, `continue-on-error: true` by design.
- `sbom` — syft 1.29.1 producing CycloneDX JSON, uploaded as a build
  artifact from the same job. Retained 90 days.

Inputs: `language`, `package-manager`, `sbom`, `gitleaks-version`,
`syft-version`.
