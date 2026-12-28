#!/usr/bin/env bash
# Bütün testleri beş bağımsız parçada aynı anda çalıştırır; geçici dosyalar data/interim/testler/ altındadır.
# Kullanım (WSL, proje klasöründen): bash scripts/test_paralel.sh
set -uo pipefail
cd "$(dirname "$(dirname "$(realpath "$0")")")"
PY="$HOME/exfilgraph/.venv/bin/python"; OUT=data/interim/testler; mkdir -p "$OUT"
declare -A PART=(
  [1]="tests/test_faz2_model.py"
  [2]="tests/test_analysis.py tests/test_history.py tests/test_alt_edges.py tests/test_graph.py tests/test_labels.py"
  [3]="tests/test_oturum.py tests/test_dogrulama.py tests/test_ortak_doh.py tests/test_docs.py tests/test_sim.py tests/test_faz3_sema.py"
  [4]="tests/test_senaryo.py tests/test_senaryo_v2.py tests/test_uyku.py tests/test_faz4.py"
  [5]="tests/test_faz5.py"
)
for f in tests/test_*.py; do  # yeni bir test dosyası sessizce atlanmasın
  [[ " ${PART[*]} " == *" $f "* ]] || { echo "Hiçbir parçada olmayan test: $f" >&2; exit 1; }
done
declare -A JOB
for i in "${!PART[@]}"; do
  # shellcheck disable=SC2086
  "$PY" -m pytest -q -p no:cacheprovider --basetemp="$OUT/tmp$i" ${PART[$i]} >"$OUT/$i.log" 2>&1 & JOB[$i]=$!
done
bad=0
for i in 1 2 3 4 5; do
  wait "${JOB[$i]}" || { bad=1; cat "$OUT/$i.log"; }
  echo "parça $i: $(tail -n 1 "$OUT/$i.log")"
done
exit $bad
