# 🧭 Repository Development Guide

This guide describes the repository's default development workflow. Its goals
are to reduce repeated coordination and rework, and to keep changes aligned
with the current project structure.

When this guide differs from workflows or code, follow the executable
repository state and update the relevant documentation as part of the related
work.

## 1. Core rules

- Respect the existing directory boundaries:
  - Shared Python utilities belong under `utils/`.
  - Pytest, Robot Framework, browser, and performance tests belong under `tests/`.
  - Learning examples belong under `skill_spring/`.
  - CI and release workflow changes belong in `.github/workflows/`.
- Do not run `git commit`, `git tag`, or `git push` without explicit approval.
- Write commit messages in English. Do not add a `Co-Authored-By` trailer.
- Never hardcode secrets, credentials, machine-specific paths, model names,
  ports, or environment-specific behavior.
- Prefer existing modules, configuration entry points, and tests
  over parallel implementations.
- Prefer stability over opportunistic optimization. Keep refactors,
  abstractions, and infrastructure migrations out of a task unless they are
  directly needed.
- When adding configuration, update `.env.example` and the relevant
  documentation.
- For user-visible changes to utilities, test behavior, or workflows, update
  the relevant documentation and the project changelog if one is maintained.
- Do not add issue/PR screenshots, review screenshots, one-off acceptance
  screenshots, or temporary visual evidence to the repository. Put them in the
  PR description, PR comments, GitHub attachments, Actions artifacts, or
  another accessible evidence link. Long-lived project diagrams may be
  committed when their filenames and meaning are not tied to a specific
  issue or PR.
- If a root `CHANGELOG.md` is maintained, keep its `[Unreleased]` section flat:
  one entry per line in the form `- [type] Description`. Allowed types are
  `feature`, `improvement`, `fix`, `docs`, `test`, and `chore`. Do not add
  category headings under `[Unreleased]`; maintainers can organize entries
  into headings when preparing a release.
- Keep the root `readme.md` navigable, with the project overview, quick start,
  main entry points, and a concise development summary easy to find. Group
  canonical repository-wide development guidance in `CONTRIBUTING.md`; put
  feature-specific details in the relevant guide when that keeps the README
  clearer.
- When changing one language version of a document, check whether a
  corresponding translation needs an update. If it does not, explain why in
  the delivery summary.
- Write comments, docstrings, and log messages clearly and accurately. Match
  the language and style of the surrounding file.

### 1.1 Pull request title guidance

- Prefer `<type>: <change summary>`, for example `fix: Correct session history
  loading`. Suggested types include `fix`, `feat`, `refactor`, `docs`,
  `chore`, `test`, and `ci`.
- Describe the actual change. Avoid prefixes that name a tool or agent, such as
  `[codex]`, `codex`, `autocode`, or `copilot`.
- This is a collaboration guideline, not a review blocker.

### 1.2 Contribution quality bar

- Do not substitute larger diffs, extra code, or patching review comments for
  sound design and convergence on the real requirement.
- Evaluate a contribution by whether it solves a clear problem, minimizes
  impact, preserves existing contracts, and covers actual risk paths—not by
  line count, file count, promotional language, or apparent scope.
- Do not use the repository as a low-cost experiment, résumé showcase, or
  contribution-farming venue. Contributors must understand the system
  contracts and complete basic self-review, integration, and validation.
- AI-assisted development is acceptable; submitting generated code without
  semantic review, validation, or refinement is not.
- After review feedback, do not patch only the specifically named line and
  claim the issue is resolved. Recheck all entry points, configuration,
  tests, documentation, workflows, and user-visible paths that implement the
  same behavior.
- If repeated review rounds reveal unresolved contract drift, duplicated
  fallbacks, tests that bypass real risk layers, or PR descriptions that
  contradict the diff, maintainers may ask for the PR to be closed and
  reworked.

## 2. AI collaboration assets

- [CLAUDE.md](CLAUDE.md) is a regular Markdown file containing the shared
  repository AI collaboration instructions and the entry point for Claude
  tooling. It does not require a symbolic link or an `AGENTS.md` file.
- [.github/copilot-instructions.md](.github/copilot-instructions.md) provides
  Copilot-specific guidance; `.github/instructions/*.instructions.md` contains
  scoped additions. Keep their shared rules consistent with `CLAUDE.md` and
  this guide instead of relying on a missing instruction source.
- Repository collaboration skills live in `.claude/skills/`. Analysis
  artifacts belong in `.claude/reviews/`; those artifacts are local by
  default, while the skills may be committed.
- If adding `.agents/skills/` or another agent-specific directory, first
  define one source of truth and synchronize other copies with a script or
  equivalent. Do not maintain duplicate content manually over time.
- When changing AI collaboration governance assets, review the collaboration
  entry points and scoped instructions for consistency.

## 3. Project overview

Sloth Python brings together test automation, shared Python utilities,
AI-assisted test generation, and learning experiments.

- `utils/`: shared configuration, database helpers, browser utilities, and AI
  test generation.
- `tests/`: pytest, Robot Framework, UI automation, and performance suites.
- `skill_spring/`: learning tracks, examples, and experiments.
- `.github/workflows/`: CI, release, and scheduled workflows.

Keep documentation with its owning utility or test area, and repository-wide
guidance in `CONTRIBUTING.md`.

## 4. Common commands

Run commands from the repository root unless a command changes directory.

### Python validation

After changing Python dependencies in `pyproject.toml`, run `uv lock`, review
and include the resulting `uv.lock`, then run `uv lock --check`. Dependabot is
configured to use the uv ecosystem; review its pull requests to confirm the
Python manifest and lockfile remain consistent.

The CI **Python lockfile check** runs before the smoke and regression jobs.
To block merges on a mismatch, a repository administrator must require this
check in the target branch's protection rule or ruleset. If the check fails,
run `uv lock` on the affected branch and include the updated lockfile.
To roll back the gate, remove the required-check rule before removing the job
and its `needs` references; restoring Dependabot's pip ecosystem may again
produce manifest-only updates.

```bash
uv lock --check
uv sync --locked --python 3.14
uvx --from ruff==0.17.6 ruff check .
uvx --from ruff==0.17.6 ruff format .
uv run --locked python -m pytest -m "not network"
uv run --locked python -m py_compile <changed_python_files>
```

### Dependency scanning

The [SCA inventory](scamanifest.yml) lists `pyproject.toml` and `uv.lock`;
it is not a scanner configuration. Map them to your scanner and verify its
dependency graph. Snyk's [uv SCM support](https://docs.snyk.io/supported-languages/supported-languages-list/python/support-for-uv)
currently does not support PEP 735 dependency groups, which hold this project's
dependencies. For scanners that cannot read those groups, generate a temporary
requirements-format export from the lockfile and configure the scanner to use
it with the synced environment:

```bash
uv sync --locked --python 3.14
uv export --locked --format requirements.txt --no-hashes --no-emit-project --output-file /tmp/sloth-python-sca-requirements.txt
```

Confirm the scanner includes direct and transitive dependencies; export alone
does not run a scan. Check your scanner's documentation for its input options.

### Pull request and CI evidence

```bash
gh pr view <pr_number>
gh pr checks <pr_number>
gh run view <run_id> --log-failed
```

## 5. Default workflow

1. Classify the task: `fix`, `feat`, `refactor`, `docs`, `chore`, `test`, or
   `review`.
2. Read the relevant implementation, configuration, tests, scripts,
   workflows, and documentation before editing.
3. Identify the affected utilities, tests, workflows, documentation, or AI
   collaboration assets.
4. Check for high-risk surfaces: configuration semantics, external service
   contracts, fallback behavior, credentials, and release workflows.
5. Make the smallest change that fully addresses the task. Do not bundle
   unrelated refactoring.
6. When documentation, scripts, or workflows disagree, trust executable code
   and workflows first, then decide whether the related documentation should
   be corrected.
7. Run the applicable checks in the validation matrix below.
8. In the final delivery, explain what changed and why, validation performed,
   anything not validated, risks, and how to roll back.

## 6. Validation matrix

### CI coverage

The active `.github/workflows/ci.yml` workflow includes these test jobs:

| Job | Trigger | Description |
| --- | --- | --- |
| `smoke-test` | Pushes and pull requests to `main` or `master` | Runs selected pytest and Robot Framework smoke suites. |
| `regression-test` | Scheduled runs and manual dispatch | Installs Playwright browsers, then runs broader pytest and Robot Framework suites. |

The workflow also runs on a schedule and supports manual dispatch. If the PR
already has relevant CI results, reference them. If CI does not cover the
changed behavior, or local and CI environments differ materially, state what
was validated locally and what remains uncovered.

### By change area

- **Python code and tests**
  - Scope: `utils/`, `tests/`, and applicable learning examples.
  - Minimum syntax check: `python -m py_compile <changed_python_files>`.
  - Run the closest deterministic tests and identify any external services
    required for broader coverage.
- **Documentation and governance**
  - Scope: `readme.md`, `CONTRIBUTING.md`, package and test guides, `CLAUDE.md`,
    `.github/copilot-instructions.md`, `.github/instructions/**`, and
    `.claude/skills/**`.
  - Code tests are not required for documentation-only changes.
  - Confirm that commands, configuration keys, filenames, and workflow names
    match the repository.
- **Workflows and repository configuration**
  - Scope: `.github/**` and project configuration files.
  - Run the closest local validation.
  - State which pipeline, release path, or deployment path is affected.
  - If GitHub Actions validation was not run, explain why and note relevant
    risks.
- **Network or third-party dependency changes**
  - Start with offline or deterministic checks.
  - Verify timeout, retry, fallback, error-message, and degradation behavior.
  - If online validation was not run, explain why.

## 7. Stability guardrails

- **Configuration and entry points**
  - For changes to settings, defaults, CLI options, or service startup, assess
    effects on local runs, GitHub Actions, and related tests.
  - Prefer new configuration that preserves a usable default and adds
    capabilities when enabled. Avoid unnecessary overlapping switches and
    mutually exclusive modes.
- **External integrations and fallback**
  - Preserve provider priority, normalization, timeouts, retries, and fallback
    behavior where applicable.
  - A single optional integration failure should not break unrelated workflows
    unless fail-fast behavior is explicitly required.
- **Workflows, releases, and packaging**
  - For changes to automatic tags, releases, or scheduled workflows, assess
    trigger conditions, artifact paths, permissions, and rollback steps.
  - Keep automatic tagging opt-in: only commit titles containing `#patch`,
    `#minor`, or `#major` should trigger version updates unless release policy
    is explicitly changed.

## 8. Issue, PR, and skill workflows

- Reuse repository skills where applicable:
  - `.claude/skills/analyze-issue/SKILL.md`
  - `.claude/skills/analyze-pr/SKILL.md`
  - `.claude/skills/fix-issue/SKILL.md`
- For issue analysis, PR review, or issue fixes, follow the relevant skill
  and save its output under `.claude/reviews/`.
- Keep skill commands, templates, validation order, and delivery structure
  aligned with `CLAUDE.md`.
- Skills should inspect CI/workflow evidence before deciding whether
  additional local validation is needed.
- Do not run operations that change remote or branch state—such as
  `git pull`, `git push`, `git tag`, or `gh pr create`—without user approval.
- Use this default PR review order:
  1. Necessity.
  2. Relevance.
  3. Suggested title (`<type>: <change summary>`, without tool/agent prefixes;
     not a hard blocker).
  4. Description completeness, checked against the repository PR template
     when one is present.
  5. Validation evidence.
  6. Implementation correctness.
  7. Merge decision.
- For `fix` PRs, explain the original problem, root cause, fix, and regression
  risks.
- Block merging for correctness or security issues, failed blocking CI,
  material contradictions between the PR description and diff, missing
  rollback steps, or repeated unresolved contract drift, patch stacking, or
  unreliable validation evidence.

### 8.1 Addressing review feedback without patch stacking

Do not add a local patch only at the line named by a reviewer and then claim
that all feedback is resolved. First understand the business contract behind
the feedback, then inspect every entry point, configuration, test, document,
workflow, and user-visible path that implements the same behavior.

After receiving review feedback:

1. List each original issue raised by the reviewer.
2. Explain its root cause, not just which lines changed.
3. Identify all affected paths, such as runtime, startup, diagnostics,
   workflows, documentation, and tests.
4. Fix the complete contract, not just the currently failing test or
   commented line.
5. Add regression coverage for the reviewer's counterexample, validate the
   real entry point, or state clearly why validation was not possible.
6. Update the PR body so its scope, validation, compatibility, risks, and
   rollback steps match the current head.

If this convergence cannot be completed, do not keep stacking patches or
claim the PR is ready to merge. Explain whether the PR should be split, closed
and reworked, or reduced to a newly agreed minimum scope.

The following are low-quality PR patterns:

- Using broad fallbacks, silent degradation, or `return False/None/[]` to hide
  an unclear contract.
- Mocking away the actual risk layer and proving only a local implementation.
- Claiming that CI closed an issue without covering the reviewer's
  counterexample.
- Allowing the PR body to disagree with the diff, validation results, or
  compatibility risks.
- Continuing to add isolated patches after review instead of converging on
  the complete behavior.
- Letting the same behavior differ across runtime, documentation, workflows,
  and tests.

Passing CI proves that automated checks passed. It does not replace semantic
review or independently prove that a reviewer's counterexample has been
addressed.

## 9. Delivery and releases

- Use this default delivery summary:
  - What changed.
  - Why it changed.
  - Validation performed.
  - Items not validated.
  - Risks.
  - Rollback steps.
- For documentation-only work, `Docs only, tests not run` is acceptable, but
  still state whether commands and filenames were checked.
- Automatic tagging should remain opt-in: only commit titles containing
  `#patch`, `#minor`, or `#major` trigger version updates.
- Create annotated tags when tagging manually.
- Prefer merging user-visible changes through a PR, with appropriate labels
  and validation notes.
