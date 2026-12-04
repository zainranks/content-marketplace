#!/bin/sh
# Runs guard.py with the first Python that works on this machine: python3, python, then uv's own.
#
# The guard must never take a session down. When nothing can run it, the call goes through: exit 1
# is a hook error that does not block, and one line on stderr says the guard was skipped.
# Only two results of an attempt are final: 0 (allowed, or a question printed as JSON) and 2 (refused).
# Anything else means that interpreter did not work (too old, a store stub), so the next one is tried.
here=$(cd "$(dirname "$0")" && pwd -P)
event=$(cat)

attempt() {
  printf '%s' "$event" | "$@" "$here/guard.py"
  code=$?
  case $code in
    0 | 2) exit "$code" ;;
  esac
}

for python in python3 python; do
  if command -v "$python" >/dev/null 2>&1; then
    attempt "$python"
  fi
done
if command -v uv >/dev/null 2>&1; then
  attempt uv run --quiet --no-project
fi

echo "content-agent guard: skipped (no working python3, python or uv on this machine)" >&2
exit 1
