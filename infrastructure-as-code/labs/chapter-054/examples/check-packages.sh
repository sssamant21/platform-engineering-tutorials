#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
chart="$here/platform-marker"
gate="$here/../helm_gate.py"
out=${1:?provide a fresh output directory}
mkdir -- "$out"
[[ $(helm version --template '{{.Version}}') == v3.18.6 ]]
helm lint --strict "$chart"
for version in 1.0.0 1.1.0; do
  helm package "$chart" --version "$version" --destination "$out"
  archive="$out/platform-marker-$version.tgz"
  for mode in install upgrade; do
    flags=()
    if [[ $mode == upgrade ]]; then flags+=(--is-upgrade); fi
    file="$out/$version-$mode.yaml"
    helm template platform-review "$archive" --namespace platform-sandbox --include-crds "${flags[@]}" > "$file"
    python3 "$gate" --render "$version" "$file"
  done
  python3 -c 'import hashlib,sys,pathlib; p=pathlib.Path(sys.argv[1]); print(hashlib.sha256(p.read_bytes()).hexdigest(),p.name)' "$archive"
done
if helm template platform-review "$archive" -n platform-sandbox --set-string owner=flux > /dev/null 2>"$out/invalid.log"; then
  echo "Unexpected owner accepted" >&2
  exit 1
fi
grep -q 'owner' "$out/invalid.log"
cp "$file" "$out/extra.yaml"
printf '%s\n' '---' 'apiVersion: v1' 'kind: Secret' 'metadata: {name: unexpected}' >> "$out/extra.yaml"
if python3 "$gate" --render "$version" "$out/extra.yaml"; then
  echo "Extra object accepted" >&2
  exit 1
else
  [[ $? == 1 ]] || exit 2
fi
echo "Four expected renders verified. Wrong owner and extra object rejected."
