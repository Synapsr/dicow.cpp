#!/usr/bin/env bash
# Takes the patch and the shared sources from one commit of Sondine, as they
# are, into sondine/, and writes that commit in sondine/COMMIT. The files in
# sondine/ are never edited here: change them in Sondine, then run this.
#
#   scripts/sync-from-sondine.sh <Sondine checkout> [commit]    (default: HEAD)
#   scripts/sync-from-sondine.sh --check <Sondine checkout>     are they still those of sondine/COMMIT?
#
# Only reads the Sondine checkout (git show).
set -euo pipefail

FILES=(
  native/dicow-worker/whisper-cpp-dicow.patch
  native/dicow-worker/sondine-dicow-worker.cpp
  native/dicow-worker/dicow-turns.c
  native/dicow-worker/dicow-turns.h
  native/dicow-worker/dicow-turns-test.c
  native/worker-common/worker-io.c
  native/worker-common/worker-io.h
  packages/engines/src/dicow-native/fixtures/transcribe-turns.jsonl
  packages/engines/src/dicow-native/fixtures/transcribe-turns-invalid.jsonl
  packages/engines/src/dicow-native/fixtures/language.tsv
  packages/engines/src/dicow-native/fixtures/language-windows.tsv
)
RUNTIME=packages/engines/src/dicow-native/runtime.ts

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHECK=0
if [ "${1:-}" = "--check" ]; then CHECK=1; shift; fi
SONDINE="${1:?usage: sync-from-sondine.sh [--check] <Sondine checkout> [commit]}"
if [ "$CHECK" = 1 ]; then
  COMMIT="$(cat "$HERE/sondine/COMMIT")"
else
  COMMIT="$(git -C "$SONDINE" rev-parse --verify "${2:-HEAD}^{commit}")"
fi

NEW="$(mktemp -d)"
trap 'rm -rf "$NEW"' EXIT
for file in "${FILES[@]}"; do
  git -C "$SONDINE" show "$COMMIT:$file" > "$NEW/$(basename "$file")"
done
echo "$COMMIT" > "$NEW/COMMIT"

# The pins Sondine builds with: whisper.cpp's revision and the patch's sha256.
runtime="$(git -C "$SONDINE" show "$COMMIT:$RUNTIME")"
revision="$(sed -n 's/^ *revision: "\([0-9a-f]\{40\}\)".*/\1/p' <<< "$runtime")"
expected="$(sed -n '/patch: {/,/}/s/^ *sha256: "\([0-9a-f]\{64\}\)".*/\1/p' <<< "$runtime")"
actual="$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$NEW/whisper-cpp-dicow.patch")"
if [ -z "$revision" ] || [ "$actual" != "$expected" ]; then
  echo "the patch at $COMMIT is $actual, and $RUNTIME names '$expected'" >&2
  exit 1
fi
printf '{\n  "whisper_cpp_revision": "%s",\n  "patch_sha256": "%s"\n}\n' "$revision" "$actual" > "$NEW/pins.json"

if [ "$CHECK" = 1 ]; then
  diff -r "$NEW" "$HERE/sondine" && echo "sondine/ is Sondine's $COMMIT"
else
  rm -rf "$HERE/sondine"
  mkdir "$HERE/sondine"
  cp "$NEW"/* "$HERE/sondine/"
  echo "sondine/ is now Sondine's $COMMIT"
fi
