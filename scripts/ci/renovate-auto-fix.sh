#!/usr/bin/env bash
set -euo pipefail

repo_root="${GITHUB_WORKSPACE:?GITHUB_WORKSPACE must be set}"

target_branch="${AUTO_FIX_BRANCH:-}"
if [[ ! "$target_branch" =~ ^(renovate|dependabot)/ ]]; then
  echo "Auto-fix is restricted to Renovate and Dependabot branches." >&2
  exit 1
fi

: "${AUTO_FIX_OUTPUT:?AUTO_FIX_OUTPUT must be set}"
: "${AUTO_FIX_GIT_NAME:?AUTO_FIX_GIT_NAME must be set}"
: "${AUTO_FIX_GIT_EMAIL:?AUTO_FIX_GIT_EMAIL must be set}"
: "${AUTO_FIX_COMMIT_MSG:?AUTO_FIX_COMMIT_MSG must be set}"

mkdir -p "$(dirname "$AUTO_FIX_OUTPUT")"
printf 'changed=false\n' > "$AUTO_FIX_OUTPUT"

cd "$repo_root"

current_branch="$(git branch --show-current)"
if [[ "$current_branch" != "$target_branch" ]]; then
  echo "Expected checked-out branch '$target_branch', found '$current_branch'." >&2
  exit 1
fi

lint_failed=0
format_failed=0

run_fixers() {
  local app_dir="$1"
  local lint_status=0
  local format_status=0

  cd "$repo_root/$app_dir"

  if [[ "$app_dir" == "apps/dsa-web-cypress-tests" ]]; then
    CYPRESS_INSTALL_BINARY=0 npm ci
  else
    npm ci
  fi

  npm run lint -- --fix --max-warnings 0 || lint_status=$?
  npm run format || format_status=$?

  if (( lint_status != 0 )); then
    echo "ESLint reported remaining issues in $app_dir." >&2
    lint_failed=1
  fi
  if (( format_status != 0 )); then
    echo "Formatting failed in $app_dir." >&2
    format_failed=1
  fi
}

run_fixers "apps/dsa-web"
run_fixers "apps/dsa-web-cypress-tests"
run_fixers "apps/dsa-web-playwright-tests"

cd "$repo_root"
git add -u -- \
  apps/dsa-web \
  apps/dsa-web-cypress-tests \
  apps/dsa-web-playwright-tests

if git diff --cached --quiet; then
  if (( lint_failed != 0 || format_failed != 0 )); then
    echo "Auto-fix commands failed without producing changes." >&2
    exit 1
  fi
  echo "No frontend lint or formatting fixes were needed."
  exit 0
fi

git config user.name "$AUTO_FIX_GIT_NAME"
git config user.email "$AUTO_FIX_GIT_EMAIL"
git commit -m "$AUTO_FIX_COMMIT_MSG"
printf 'changed=true\n' > "$AUTO_FIX_OUTPUT"
