# Finds Blood and Clang for Git Bash: . ./env.sh
# They are looked for in .tools/blood and .tools/llvm, or where BLOOD_TOOLS points; nothing is installed.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLOOD_TOOLS="${BLOOD_TOOLS:-$here/.tools}"
if [ -f "$BLOOD_TOOLS/llvm/bin/clang.exe" ]; then export BLOOD_CC="$(cygpath -w "$BLOOD_TOOLS/llvm/bin/clang.exe")"; fi
# Blood refuses a cache inside the project, so it lives in the temp folder and can be deleted any time.
export BLOOD_CACHE_DIR="${BLOOD_CACHE_DIR:-$(cygpath -w "$TEMP")\\blood-archive-cache}"
export BLOOD_PKG_CACHE="${BLOOD_PKG_CACHE:-$BLOOD_CACHE_DIR\\pkgs}"
if [ -f "$BLOOD_TOOLS/blood/bin/blood.exe" ]; then blood() { "$BLOOD_TOOLS/blood/bin/blood.exe" "$@"; }; fi
