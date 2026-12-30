# Project Governance

## Governance model

Text Fitter uses a **single-maintainer (benevolent dictator) governance model**.

- **Project owner and lead maintainer:** `AlexMultiAgent`
  (<https://github.com/AlexMultiAgent>), reachable at `zhangven@gmail.com`
  (also recorded as `author` and `contact` in `manifest.yaml`).
- **Proposals and decisions:** changes are proposed through GitHub Issues and
  pull requests on
  <https://github.com/AlexMultiAgent/dify-plugin-text-fitter>. The maintainer
  evaluates technical fit, security impact on the plugin's guarantees, test
  coverage and maintenance cost, then decides whether to merge or close.
- **Dispute resolution:** disagreements about design, bug triage or scope are
  discussed in the relevant GitHub Issue with technical reasoning. The
  maintainer records the final decision and its rationale in that thread and
  closes or merges accordingly. Users and contributors who disagree with a
  decision are always free to fork the MIT-licensed project.

## Roles and responsibilities

The key roles, the people holding them today, and their required duties are:

| Role | Who holds it | Responsibilities |
| ---- | ------------ | ---------------- |
| Owner / lead maintainer | `AlexMultiAgent` | Triage issues and security reports; review every pull request; keep branch-protection gates (`test` and `Analyze (python)`) green; enforce coding standards, test policy and Code of Conduct; cut releases from `v*` tags; maintain the Dify Marketplace submission; respond to vulnerability reports within the timelines in `SECURITY.md`. |
| Contributors | External developers and maintainers of pull requests | Follow the coding standards below; add automated tests for major new functionality; sign off commits under the DCO; keep pull requests focused; keep CI passing and respond to review feedback. |
| Users and reporters | Anyone using the plugin or tracking it | Report bugs through GitHub Issues; report suspected vulnerabilities privately per `SECURITY.md`; state reproduction steps and plugin version. |

This section identifies who currently holds each role: the role of owner and
lead maintainer is held by `AlexMultiAgent`, and there are no additional
commit-access maintainers today. When a co-maintainer is added, their GitHub
handle and the role they share will be recorded in this table.

## Developer Certificate of Origin

The project uses the **Developer Certificate of Origin (DCO)** from
<https://developercertificate.org/> as its legal mechanism for contributors to
assert that they are authorized to make their contributions under the MIT
license. This policy applies to all new non-trivial contributions submitted
from the date this policy was adopted (December 2026) onward; commits merged
before adoption predate the requirement.

To certify a commit, add a `Signed-off-by:` line matching the commit author
name and email address. Git adds it automatically with:

```bash
git commit -s -m "fix: describe the change"
```

```text
Signed-off-by: Jane Doe <jane.doe@example.com>
```

Adding that line certifies the DCO version 1.1 statement:

1. The contribution was created in whole or in part by me and I have the right
   to submit it under the open source license indicated in the file; or
2. The contribution is based upon previous work that, to the best of my
   knowledge, is covered under an appropriate open source license and I have
   the right under that license to submit that work with modifications,
   whether created in whole or in part by me, under the same open source
   license (unless I am permitted to submit under a different license), as
   indicated in the file; or
3. The contribution was provided directly to me by some other person who
   certified (1), (2) or (3) and I have not modified it.
4. I understand and agree that this project and the contribution are public
   and that a record of the contribution (including all personal information
   I submit with it, including my sign-off) is maintained indefinitely and may
   be redistributed consistent with this project or the open source license(s)
   involved.

`Signed-off-by` is a Developer Certificate of Origin assertion, not an
endorsement or co-authorship claim. The maintainer signs off maintainer-authored
commits from the adoption date onward as well.

## Coding standards and contribution requirements

Python is the project's primary language (Python 3.12, matching the plugin
runner declared in `manifest.yaml`).

- **Style guide:** PEP 8 as enforced and formatted by Ruff. Configuration lives
  in `[tool.ruff.lint]` in `pyproject.toml`:
  - Enabled rule families: `E`, `W` (pycodestyle errors and warnings), `F`
    (Pyflakes), `I` (isort), `UP` (pyupgrade), `B` (flake8-bugbear), `C4`
    (comprehensions), `SIM` (flake8-simplify), `RUF` (Ruff-specific), `BLE`
    (blind except) and `S` (flake8-bandit security rules).
  - `RUF001`–`RUF003` (ambiguous-unicode) are disabled globally because CJK
    punctuation and literals such as `。！？` and `「」` are intentional data in
    a multilingual sentence splitter.
  - `S101` (assert usage) is ignored only for `tests/**` where assertions are
    the test oracle. Plugin runtime code (`tools/`, `provider/`) uses explicit
    checks so behavior never depends on `python -O`.
- **Formatting and line endings:** `uv run ruff format --check` must pass. Text
  files are checked out with LF endings via `.gitattributes`.
- **Inline exceptions:** `noqa` comments must name the exact rule code and be
  accompanied by a comment explaining why the exception is needed. Such
  exceptions are expected to stay rare (today: one blind `except Exception`
  fallback that enforces `max_chars` in `tools/smart_trim.py`, and two
  fixed-argv `subprocess` calls in `scripts/`).
- **Runtime footprint:** `tools/` and `provider/` use Python standard library
  modules only plus the Dify SDK. New runtime dependencies must be justified
  (they are packaged for offline sandbox execution and increase supply-chain
  risk) and must be FLOSS-compatible.
- **Acceptable change requirements (enforced for acceptance):**
  1. All CI checks pass: Ruff check, Ruff format check, unit tests with
     statement coverage (`coverage report` enforcing `fail_under = 80` on
     `tools/` and `provider/`), `uv audit --locked`, and package verification.
  2. **Test policy:** tests **MUST** be added to the automated test suite
     (`tests/`) for every major new functionality and for run-time bugs fixed.
     Behavior changes add cases to `tests/test_smart_trim.py` (or
     `tests/test_smoke_package.py` for the smoke validator), and output
     contract changes are also exercised by the fuzz target
     `tests/fuzz_smart_trim.py`.
  3. Documentation (`README.md`, `docs/architecture.md`, `SECURITY.md` as
     applicable) is updated in the same pull request so it matches the shipped
     behavior and version.
  4. Pull requests target `main` and are merged only after passing the required
     status checks (`test` and `Analyze (python)`); see `README.md` under
     Contributing for branch protection details.

## Code of conduct

Community conduct is governed by the Contributor Covenant Code of Conduct in
[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Reports go to the maintainer at
`zhangven@gmail.com` as described there, and the maintainer enforces the
escalation ladder in that document.

## Continuation and succession

This section is the project's continuity plan. Its goal is that, within **one
week** of confirming that a maintainer has died, become incapacitated or is
unwilling or unable to continue, someone can create and close issues, accept
proposed changes and release new versions.

### Current state (stated plainly)

- `AlexMultiAgent` is currently the **only account with direct write/admin
  access** to `AlexMultiAgent/dify-plugin-text-fitter`. Direct merge rights on
  that exact GitHub repository therefore have a bus factor of 1.
- No second maintainer is claimed here. Continuity below relies on mechanisms
  that exist today without inventing personnel.

### Why the project does not depend on unescrowed keys or services

- **Zero external services and credentials at runtime:** the plugin runs
  entirely inside the Dify plugin sandbox using Python's standard library and
  the Dify SDK. It calls no network APIs and needs no API keys.
- **Zero project-owned domains, certificates or signing keys:** the canonical
  project URL is a GitHub repository URL. Release signing uses Sigstore keyless
  signing (OpenID Connect) bound to whichever GitHub repository runs
  `.github/workflows/release.yml` — no private signing key is stored on a
  maintainer's computer or in a password manager that would die with access.
- **Self-contained release automation:** the entire build, byte-for-byte
  package verification and Sigstore attestation pipeline is committed in
  `.github/workflows/release.yml` and `scripts/verify_package.py`. It uses
  GitHub's ephemeral `GITHUB_TOKEN` and OIDC, so it works in any fork without
  copying secrets.
- **Irrevocable MIT license:** everyone already holds legal rights to copy,
  modify, sublicense and redistribute the source, tests, documentation and
  workflows. No copyright assignment, CLA or proprietary asset blocks a fork
  from continuing development.

### Continuation runbook (executable within 24 hours, well inside one week)

If the maintainer is confirmed lost (no response after two weeks on both a
GitHub Issue and the maintainer email address, or confirmation from family or
estate):

1. **Hours 0–1 — establish a canonical successor repository.** A successor
   (an active contributor, a trusted person named by the maintainer's estate,
   or any community member) forks
   `https://github.com/AlexMultiAgent/dify-plugin-text-fitter` into an account
   or organization they control. The fork contains full git history and tags,
   `CODE_OF_CONDUCT.md`, `SECURITY.md`, `GOVERNANCE.md`, all tests, fuzz target
   and CI/release workflows.
2. **Hours 1–4 — restore issue tracking (create, triage, close).** On GitHub a
   fork owner can enable the **Issues** tab in Settings immediately. The
   successor opens a pinned tracking issue listing every open issue from the
   upstream tracker by URL (all issues are public and readable without write
   access) and triages/closes them on the successor repository. If upstream
   access is later restored to a new maintainer, GitHub's issue-transfer
   feature or cross-repository links reconnect the threads.
3. **Hours 1–24 — resume code review and merging.** Enable GitHub Actions on
   the fork (GitHub prompts a button to enable workflows on a fork). The
   successor administers branch protection on their fork, reviews incoming
   pull requests, and merges once `CI` and `CodeQL` pass. Pull requests open on
   the old repository can be pushed to new branches on the fork using the
   public `pull/<N>/head` refs and opened as new PRs against the successor
   branch.
4. **Hours 1–24 — release new versions.** Update `version` and `meta.version`
   in `manifest.yaml` and `version` in `pyproject.toml`, run `uv lock`, and push
   a `v<version>` tag to the successor repository. `.github/workflows/release.yml`
   builds the `.difypkg` from a clean checkout of the tag, verifies every
   packaged file byte-for-byte against the tag's git blobs, attests it with
   Sigstore provenance and publishes the GitHub Release with SHA256. Users can
   verify the new attestation with `gh attestation verify` pointing at the
   successor repository (`--repo <new-owner>/<new-repo>`).
5. **Days 1–7 — redirect users and Dify Marketplace.** Point `repo` and
   `homepage_url` in `manifest.yaml` and README links at the successor
   repository and publish a patch release there. Open a pull request to
   `langgenius/dify-plugins` replacing the plugin package and updating its
   repository URL to the successor — the Dify marketplace review process is
   open and any community member may submit that pull request.

Each of the three capabilities required by continuity — creating and closing
issues, accepting proposed changes, and releasing software — can be restored on
the successor repository well within **one day**, and strictly within the
one-week limit even with Marketplace review delay (users can install the
`.difypkg` from GitHub Releases immediately by manual upload).

If a trusted backup person with repository access is designated in the future,
their GitHub handle and access role will be added under "Roles and
responsibilities" above as an additional in-place continuity path.
