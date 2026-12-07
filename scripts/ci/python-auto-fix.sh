#!/usr/bin/env bash
set -euo pipefail

repo_root="${GITHUB_WORKSPACE:?GITHUB_WORKSPACE must be set}"
target_branch="${AUTO_FIX_BRANCH:?AUTO_FIX_BRANCH must be set}"
: "${AUTO_FIX_FILES:?AUTO_FIX_FILES must be set}"
: "${AUTO_FIX_OUTPUT:?AUTO_FIX_OUTPUT must be set}"
: "${AUTO_FIX_PATCH:?AUTO_FIX_PATCH must be set}"

printf 'changed=false\n' > "$AUTO_FIX_OUTPUT"
cd "$repo_root"

current_branch="$(git branch --show-current)"
if [[ "$current_branch" != "$target_branch" ]]; then
  echo "Expected checked-out branch '$target_branch', found '$current_branch'." >&2
  exit 1
fi

mapfile -d '' -t files < "$AUTO_FIX_FILES"
if (( ${#files[@]} == 0 )); then
  echo "No Python files changed; skipping auto-fix."
  exit 0
fi

python -m ruff check --fix-only --no-unsafe-fixes --force-exclude -- "${files[@]}"
python -m ruff format --force-exclude -- "${files[@]}"
git --literal-pathspecs add -u -- "${files[@]}"

if git diff --cached --quiet; then
  echo "No Python lint or formatting fixes were needed."
  exit 0
fi

git diff --cached --binary > "$AUTO_FIX_PATCH"
printf 'changed=true\n' > "$AUTO_FIX_OUTPUT"
