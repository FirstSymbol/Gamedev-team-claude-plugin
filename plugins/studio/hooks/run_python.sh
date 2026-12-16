# Run a studio hook script with the first real Python 3 on PATH: python3/python -> py -3.
# Modeled on the security-guidance plugin's sg-python.sh (github.com/anthropics/claude-plugins-official).
# POSIX sh. hooks.json SOURCES it in the hook shell (saves one shell start, ~50 ms on Git Bash):
#   STUDIO_HOOK="${CLAUDE_PLUGIN_ROOT}/hooks/x.py" . "${CLAUDE_PLUGIN_ROOT}/hooks/run_python.sh"
# Standalone also works: sh run_python.sh <script.py>
# - Skips Microsoft Store aliases (...\WindowsApps\python*.exe): a stub, not a Python, until installed.
# - PYTHONUTF8=1: UTF-8 stdin/stdout/open() on Windows (default code page is cp125x).
# - python -S: hooks are stdlib-only; skipping site import halves Python start-up (~75 -> ~40 ms).
# - Converts an MSYS drive path (/c/x) to c:/x for a native Windows python. No forks in the lookup.
# - No Python at all: exit 0 silently; studio hooks are advisory and fail open.
export PYTHONUTF8=1
_sh_target=${STUDIO_HOOK:-$1}
case "${OSTYPE:-}:$_sh_target" in
    msys*:/?/*|cygwin*:/?/*)
        _sh_rest=${_sh_target#/?/}
        _sh_drive=${_sh_target%"/$_sh_rest"}
        _sh_target="${_sh_drive#/}:/$_sh_rest" ;;
esac
[ -n "$_sh_target" ] || exit 0

_sh_find() {  # $@ = names; sets _sh_py to the first match on PATH (one pass, python3 before python
    _sh_py=""  #  in each dir), skipping Store aliases; one pass keeps it ~10 stats on Windows
    _sh_ifs=$IFS; IFS=:; set -f
    for _sh_d in $PATH; do
        case "$_sh_d" in *WindowsApps*|"") continue ;; esac
        for _sh_n in "$@"; do
            for _sh_f in "$_sh_d/$_sh_n" "$_sh_d/$_sh_n.exe"; do
                if [ -f "$_sh_f" ] && [ -x "$_sh_f" ]; then _sh_py=$_sh_f; break 3; fi
            done
        done
    done
    IFS=$_sh_ifs; set +f
    [ -n "$_sh_py" ]
}

if _sh_find python3 python; then exec "$_sh_py" -S "$_sh_target"; fi
if _sh_find py; then exec "$_sh_py" -3 -S "$_sh_target"; fi
exit 0
