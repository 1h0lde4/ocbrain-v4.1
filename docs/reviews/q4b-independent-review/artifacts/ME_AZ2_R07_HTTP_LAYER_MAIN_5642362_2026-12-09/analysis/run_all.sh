#!/usr/bin/env bash
# AZ2 / R07 runner (executes the review probes; changes no repository file).
# usage: run_all.sh <package dir> <baseline tree> <main tree> <venv python>
# Trees are clean `git archive` extractions. A throwaway random API token is generated per run and never recorded.
PKG=$1; BASE=$2; MAIN=$3; PY=$4
export HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8
TOKEN=$("$PY" -c 'import secrets;print(secrets.token_urlsafe(32))')
REC=$PKG/recorded; mkdir -p "$REC"
manifest() { (cd "$1" && find . -type f -print0 | sort -z | xargs -0 sha256sum); }   # null-delimited: file names contain spaces
W=$(mktemp -d); manifest "$BASE" > "$W/base_before.txt"; manifest "$MAIN" > "$W/main_before.txt"
echo "baseline: $(wc -l < "$W/base_before.txt") files, tree fingerprint $(sha256sum < "$W/base_before.txt" | cut -d' ' -f1)" >  "$REC/TREE_INTEGRITY.txt"
echo "main:     $(wc -l < "$W/main_before.txt") files, tree fingerprint $(sha256sum < "$W/main_before.txt" | cut -d' ' -f1)" >> "$REC/TREE_INTEGRITY.txt"
printf 'label\trc\tstdout_bytes\tseconds\n' > "$REC/RUN_INDEX.tsv"
run() {  # label tree probe
  label=$1; tree=$2; probe=$3; out=$REC/$label
  mkdir -p "$(dirname "$out")"; home=/tmp/az2/home/$(echo "$label" | tr '/' '_'); mkdir -p "$home"
  s=$(date +%s)
  ( cd "$tree" && HOME="$home" OCBRAIN_API_TOKEN="$TOKEN" timeout 280 "$PY" "$probe" > "$out.stdout" 2> "$out.stderr"; echo $? > "$out.rc" )
  e=$(date +%s)
  printf '%s\t%s\t%s\t%s\n' "$label" "$(cat "$out.rc")" "$(wc -c < "$out.stdout")" "$((e-s))" >> "$REC/RUN_INDEX.tsv"
}
O=$PKG/probes/original; A=$PKG/probes/adapted; N=$PKG/probes/new
for pr in rev_probe_i rev_probe_j2 rev_probe_k rev_probe_j3 rev_probe_j4; do
  run "base_2491ae4/original/$pr" "$BASE" "$O/$pr.py"
done
run "base_2491ae4/control/probe_auth_control" "$BASE" "$N/probe_auth_control.py"
run "main_5642362/control/probe_auth_control" "$MAIN" "$N/probe_auth_control.py"
for pr in rev_probe_i rev_probe_j2 rev_probe_k rev_probe_j3 rev_probe_j4; do
  run "main_5642362/original/$pr" "$MAIN" "$O/$pr.py"
done
for pr in rev_probe_i rev_probe_j2 rev_probe_k; do
  run "main_5642362/adapted/$pr" "$MAIN" "$A/$pr.py"
done
manifest "$BASE" > "$W/base_after.txt"; manifest "$MAIN" > "$W/main_after.txt"
HERE=$(dirname "$0")
{ echo "--- after the runs ---"; python3 "$HERE/tree_diff.py" "$W/base_before.txt" "$W/base_after.txt" baseline; echo "tree_diff exit (baseline): $?";
  python3 "$HERE/tree_diff.py" "$W/main_before.txt" "$W/main_after.txt" main; echo "tree_diff exit (main): $?"; } >> "$REC/TREE_INTEGRITY.txt" 2>&1
echo done > "$REC/.finished"
