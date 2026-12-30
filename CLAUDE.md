# Repository AI Collaboration Instructions

This regular Markdown file (not a symlink) is the shared AI collaboration
entry point for Claude. Keep the
[Copilot entry point](.github/copilot-instructions.md) and scoped instructions
consistent with it. Detailed contributor rules live in
[CONTRIBUTING.md](CONTRIBUTING.md); setup and product guides start at
[readme.md](readme.md).

## Find the relevant instructions

Read the applicable scoped guide before editing.

| Area | Location | Instructions |
| --- | --- | --- |
| Shared utilities | `utils/` | [Utilities guide](utils/readme.md) |
| Tests | `tests/` | [Testing guide](tests/testing_guide.md) |
| Documentation and collaboration | Root guides, `.github/`, `.claude/skills/` | [Governance](.github/instructions/governance.instructions.md) |
| CI | `.github/workflows/` | [Governance](.github/instructions/governance.instructions.md) and [CI guide](tests/testing_guide.md#test-results-and-ci) |

## Change safely

- Inspect the implementation first; reuse existing modules, helpers, scripts,
  and test fixtures. Make focused, complete changes without unrelated
  cleanup or broad refactoring.
- Preserve existing public behavior, output formats, and defaults unless the
  task explicitly changes them.
- Preserve optional-integration resilience; a failure in one integration must
  not break unrelated workflows.
- Preserve Python 3.14+ compatibility and the existing file's style. Use clear
  names, proper types, and brief comments only for non-obvious logic.
- Prefer the standard library and existing dependencies; justify new packages.
  Use stable selectors and shared helpers for UI automation.
- Never hardcode credentials or expose secrets in logs, examples, or test data.
  Update [.env.example](.env.example) and related guides when configuration changes.
- Do not manually edit generated assets or files under `temps/` unless requested.
  Preserve unrelated worktree changes; do not discard work or perform destructive
  Git operations without explicit approval.
- Do not commit, tag, push, or create a remote pull request without user approval.
  Preserve opt-in version tagging through `#patch`, `#minor`, and `#major`.

## Validate the affected behavior

Start with the smallest deterministic check; expand to relevant suites or full
pytest for cross-cutting changes. Use the configured environment and existing
[Just recipes](justfile) or commands in the [testing guide](tests/testing_guide.md).

- **Python:** run the affected pytest file, `python -m py_compile` on changed
  Python files, and targeted Ruff lint/format checks. Use markers declared in
  [pyproject.toml](pyproject.toml), not invented selectors. Do not format unrelated
  files; distinguish existing failures from regressions.
- **Robot Framework:** run the affected suite or a dry run. Offline tests must
  not require live services or credentials.
- **Documentation:** verify referenced paths and commands and run
  `git diff --check`; application tests are not required. For governance edits,
  check the collaboration entry points and scoped guides for consistency.

`just verify` performs setup, build, and the configured DSA test suites; it is
not a substitute for choosing focused checks or for testing unrelated demo suites.

## Keep documentation and handoffs useful

- Keep the root README navigable, with the overview and quick start easy to find.
  Place detailed guides beside their code or tests, for example the
  [utilities guide](utils/readme.md).
- Keep related translations consistent; explain when no counterpart is updated.
- [Repository collaboration skills](.claude/skills/README.md) live in
  `.claude/skills/`; local review artifacts belong in `.claude/reviews/`, not
  shared instruction files.
- Prefer PR titles in `<type>: <change summary>` form without tool-name prefixes.
- Report what changed and why, validation commands/results, compatibility impact,
  and limitations. Never claim unrun checks passed.
