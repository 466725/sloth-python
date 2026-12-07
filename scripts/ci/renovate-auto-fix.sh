#!/usr/bin/env bash
set -euo pipefail

repo_root="${CI_PROJECT_DIR:-${GITHUB_WORKSPACE:-}}"
if [[ -z "$repo_root" ]]; then
  echo "CI_PROJECT_DIR or GITHUB_WORKSPACE must be set." >&2
  exit 1
fi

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

if [[ -n "${AUTO_FIX_GITLAB_TOKEN:-}" ]]; then
  : "${CI_SERVER_URL:?CI_SERVER_URL must be set when running in GitLab CI}"
  : "${CI_PROJECT_PATH:?CI_PROJECT_PATH must be set when running in GitLab CI}"
  gitlab_url="${CI_SERVER_URL%/}"
  gitlab_protocol="${gitlab_url%%://*}"
  gitlab_host="${gitlab_url#*://}"
  git fetch --no-tags \
    "${gitlab_protocol}://gitlab-ci-token:${AUTO_FIX_GITLAB_TOKEN}@${gitlab_host}/${CI_PROJECT_PATH}.git" \
    "+refs/heads/${target_branch}:refs/remotes/origin/${target_branch}"
  git checkout -B "$target_branch" "refs/remotes/origin/$target_branch"
  git remote set-url origin "${gitlab_url}/${CI_PROJECT_PATH}.git"
  unset AUTO_FIX_GITLAB_TOKEN CI_JOB_TOKEN CI_REPOSITORY_URL
else
  current_branch="$(git branch --show-current)"
  if [[ "$current_branch" != "$target_branch" ]]; then
    echo "Expected checked-out branch '$target_branch', found '$current_branch'." >&2
    exit 1
  fi
fi

lint_failed=0
format_failed=0

run_fixers() {
  local app_dir="$1"
  local lint_status=0
  local format_status=0

  cd "$repo_root/$app_dir"

  if [[ "$app_dir" == "apps/dsa-web-cypress-tests" ]]; then
    env -u CI_JOB_TOKEN -u CI_REPOSITORY_URL CYPRESS_INSTALL_BINARY=0 npm ci
  else
    env -u CI_JOB_TOKEN -u CI_REPOSITORY_URL npm ci
  fi

  env -u CI_JOB_TOKEN -u CI_REPOSITORY_URL \
    npm run lint -- --fix --max-warnings 0 || lint_status=$?
  env -u CI_JOB_TOKEN -u CI_REPOSITORY_URL npm run format || format_status=$?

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
