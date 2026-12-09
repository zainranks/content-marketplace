#!/bin/sh
# Runs guard.py with the first Python that works on this machine: python3, python, then uv's own.
#
# The guard must never take a session down. When nothing can run it, the call goes through: exit 1
# is a hook error that does not block, and one line on stderr says the guard was skipped and why.
# Three results of an attempt are final: 0 (allowed, or a question printed as JSON), 2 (refused), and
# the guard's own "skipped" note (the guard ran and failed: another Python would fail the same way).
# Anything else means that interpreter did not work (too old, a store stub), so the next one is tried.
here=$(cd "$(dirname "$0")" && pwd -P)
event=$(cat)
skipped_note="content-agent guard: skipped"
tried=""

attempt() {
  # The guard's stdout goes straight through (fd 3); its stderr is kept to be read, then passed on.
  { errors=$(printf '%s' "$event" | "$@" "$here/guard.py" 2>&1 1>&3 3>&-); code=$?; } 3>&1
  if [ -n "$errors" ]; then
    printf '%s\n' "$errors" >&2
  fi
  case $code in
    0 | 2) exit "$code" ;;
  esac
  case $errors in
    *"$skipped_note"*) exit 1 ;;
  esac
  tried="$tried $1"
}

for python in python3 python; do
  if command -v "$python" >/dev/null 2>&1; then
    attempt "$python"
  fi
done
if command -v uv >/dev/null 2>&1; then
  attempt uv run --quiet --no-project
fi

if [ -n "$tried" ]; then
  echo "$skipped_note (none of these could run it:$tried; the lines above say why)" >&2
else
  echo "$skipped_note (no python3, python or uv found on this machine)" >&2
fi
exit 1
