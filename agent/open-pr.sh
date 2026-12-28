#!/bin/bash
# Commits named files of the agent's clone and opens a pull request as the bot.
# A person starts it: node --env-file=.env agent/as-bot.ts [--tests] open-pr <bot/branch> <title> <body file> <file>...
# A finding draft needs no pull request, only its branch: ... open-pr --draft <F-001>
set -euo pipefail
stop() { echo "Stopped: $1" >&2; exit 2; }
if [ "${1:-}" = --draft ]; then
  [[ $# = 2 && $2 =~ ^F-[0-9]+$ ]] || stop 'usage: open-pr --draft <F-001>'
  draft=$2
  # Publish bug looks for exactly this branch and reads only this folder.
  set -- "bot/finding-${draft,,}" "Draft of finding $draft" /dev/null "findings/$draft"
fi
[ $# -ge 4 ] || stop 'usage: open-pr <bot/branch> <title> <body file> <file>...'
branch=$1 title=$2 body=$3
shift 3
[[ $branch =~ ^bot/[a-z0-9-]+$ ]] || stop 'the branch must look like bot/some-name'
[ -n "${GH_TOKEN:-}" ] || stop 'start this through agent/as-bot.ts'
main=${MAIN_DIR:-/work/repo}
case ${REPO:=ai-test-flow} in
  ai-test-flow) cd "$main" ;;
  ai-test-flow-tests) cd "${TESTS_DIR:-/work/tests}" ;;
  *) stop "unknown repository $REPO" ;;
esac
if [ -n "${draft:-}" ]; then
  [ "$REPO" = ai-test-flow ] || stop 'a finding belongs to ai-test-flow'
  [ -f "$1/finding.json" ] || stop "$1/finding.json does not exist"
else
  for file in "$@"; do [ -f "$file" ] || stop "$file is not a file"; done
fi
git diff --cached --quiet || stop 'files are already staged; only the named files may be committed'

repo=AndreyPilipchenko/$REPO
export GIT_TERMINAL_PROMPT=0
remote() { git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f' "$@"; }

remote fetch -q "https://github.com/$repo.git" main
# Starts from the current main and carries the uncommitted files over.
git switch -q -c "$branch" FETCH_HEAD
# Files copied from Windows look executable, and Publish bug refuses programs in a draft.
git ${draft:+-c core.fileMode=false} add -- "$@"
python3 "$main/scripts/check_local_files.py"
printf '%s\n%s\n' "$title" "$(cat "$body")" | python3 "$main/scripts/check_work_item_links.py"
if [ "$REPO" = ai-test-flow ]; then
  npm ci --silent --ignore-scripts
  # The script tests build a report with the tools of the test repository.
  [ -e ai-test-flow-tests/.git ] || git clone -q https://github.com/AndreyPilipchenko/ai-test-flow-tests.git ai-test-flow-tests
  git -C ai-test-flow-tests fetch -q https://github.com/AndreyPilipchenko/ai-test-flow-tests.git main
  git -C ai-test-flow-tests checkout -q --detach FETCH_HEAD
  npm ci --silent --ignore-scripts --prefix ai-test-flow-tests
  check=test:scripts
else
  check=typecheck
fi
npm run --silent "$check" > /tmp/tests.txt 2>&1 || { tail -40 /tmp/tests.txt; stop "$check failed"; }
if [ "$REPO" = ai-test-flow ]; then
  python3 -m unittest discover -s scripts > /tmp/tests.txt 2>&1 || { tail -40 /tmp/tests.txt; stop 'the Python script tests failed'; }
fi
git -c user.name='ai-test-flow bot' -c user.email='bot@example.test' commit -q -m "$title"
git show --stat --format='%h %s' HEAD
remote push -q "https://github.com/$repo.git" "$branch"
if [ -n "${draft:-}" ]; then echo "Pushed $branch. Start Publish bug for $draft on main"; exit; fi

node -e '
  const [head, title, file] = process.argv.slice(1);
  const body = require("node:fs").readFileSync(file, "utf8");
  console.log(JSON.stringify({ title, body, head, base: "main" }));
' "$branch" "$title" "$body" |
  curl -sS --fail-with-body -X POST "https://api.github.com/repos/$repo/pulls" \
    -H "Authorization: Bearer $GH_TOKEN" -H 'Accept: application/vnd.github+json' --data @- |
  node -p 'JSON.parse(require("node:fs").readFileSync(0, "utf8")).html_url'
