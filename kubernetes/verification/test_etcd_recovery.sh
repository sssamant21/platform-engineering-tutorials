#!/usr/bin/env bash
# Linux only. Run in a disposable, isolated environment with matching etcd 3.6 tools.
set -euo pipefail
umask 077
if compgen -A variable ETCD >/dev/null; then echo 'Clear etcd environment overrides' >&2; exit 1; fi
export HOME=$(mktemp -d)
pid=''
stop_member() {
    if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" || true; pid=''; fi
}
trap 'stop_member; rm -rf -- "$HOME"' EXIT
chapter="$(dirname "$0")"/../chapters/072-*.md
# Extract just the two consecutive offline lab blocks from this trusted checkout.
python3 - $chapter >"$HOME/restore.sh" <<'PY'
import re,sys,pathlib
parts=re.findall(r'^\x60{3}bash\n(.*?)^\x60{3}',pathlib.Path(sys.argv[1]).read_text(),re.M|re.S)
assert len(parts)==7 and 'Expected SHA-256' in parts[5] and '--mark-compacted' in parts[6]
print(*parts[5:],sep='\n')
PY
cd "$HOME"
mkdir etcd-lab-input
input="$HOME/etcd-lab-input/snapshot.db"
client=http://127.0.0.1:32379
ctl() { etcdctl --endpoints="$client" --command-timeout=2s "$@"; }
start_member() {
    local peer=$3
    etcd --name "$1" --data-dir "$2" --listen-client-urls "$client" --advertise-client-urls "$client" \
        --listen-peer-urls "$peer" --initial-advertise-peer-urls "$peer" --initial-cluster "$1=$peer" "${@:4}" >"$1.log" 2>&1 &
    pid=$!
    for i in {1..60}; do
        kill -0 "$pid" || { tail "$1.log"; return 1; }
        if grep -q 'ready to serve client requests' "$1.log" && ctl endpoint health; then return; fi
        sleep .2
    done
    return 1
}
start_member original "$HOME/source" http://127.0.0.1:32381
ctl put marker before
ctl snapshot save "$input"
ctl put marker after
stop_member
if printf '%064d\n' 0 | bash restore.sh >invalid.log 2>&1; then exit 1; fi
grep -q 'Digest mismatch' invalid.log
sha256sum "$input" | cut -d' ' -f1 | bash restore.sh >restore.log
grep 'Source revision' restore.log
start_member recovery-1 "$HOME"/ch072-restore.*/member-1 https://127.0.0.1:32380 --peer-auto-tls
[[ $(ctl get marker --print-value-only) == before ]]
if ctl get marker --rev=2 >old.log 2>&1; then exit 1; fi
grep -q 'compacted' old.log
ctl put marker recovered
[[ $(ctl get marker --print-value-only) == recovered ]]
echo 'PASS digest rejection, revision bump, isolated restart, point recovery, compaction and new writes'
