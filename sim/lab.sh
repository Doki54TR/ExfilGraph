#!/usr/bin/env bash
# Yalıtılmış laboratuvar: iç cihazlar (10.10.0.0/24) <-> ağ geçidi <-> dış hedefler (203.0.113.0/24).
# Ad alanlarının dış ağa rotası YOKTUR. Root ister. Kullanım: lab.sh <senaryo.json> <boş_çıktı_dizini>
# EG_ONEK farklı olan laboratuvarlar aynı anda çalışabilir.
set -euo pipefail
P=${EG_ONEK:-eg}
CONF=$(realpath "$1"); mkdir -p "$2"; OUT=$(realpath "$2")
if [ -n "$(ls -A "$OUT")" ]; then echo "Çıktı dizini boş değil: $OUT" >&2; exit 1; fi
exec 9>"/run/lock/exfilgraph-$P.lock"
flock -n 9 || { echo "'$P' önekli laboratuvar zaten çalışıyor" >&2; exit 1; }

HERE=$(dirname "$(realpath "$0")"); TMP=$(mktemp -d)
drop_namespaces() {
  for ns in $(ip netns list | awk -v p="$P-" 'index($1, p) == 1 {print $1}'); do
    ip netns pids "$ns" | xargs -r kill 2>/dev/null || true
    ip netns del "$ns"
  done
}
cleanup() {
  drop_namespaces; wait 2>/dev/null || true
  for f in key.pem cert.pem; do if [ -e "$TMP/$f" ]; then unlink "$TMP/$f"; fi; done
  rmdir "$TMP"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
drop_namespaces  # kilit bizde: kalanlar yarıda kesilmiş eski bir koşuya aittir

EG_SAAT=$(python3 -c "import time; print(time.time() - time.clock_gettime(time.CLOCK_MONOTONIC_RAW))")
export EG_SAAT  # tüm süreçlerin ortak saati, bkz. ortak.now

NS=$(python3 - "$CONF" <<'PY'
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))
for n, d in c["cihazlar"].items(): print(n, d["ip"], "ic", 0)
for n, d in c["sunucular"].items(): print(n, d["ip"], "dis", d["gecikme_ms"])
PY
)
ip netns add "$P-gw"
for side in ic dis; do
  ip -n "$P-gw" link add br-$side type bridge; ip -n "$P-gw" link set br-$side up
done
ip -n "$P-gw" addr add 10.10.0.1/24 dev br-ic
ip -n "$P-gw" addr add 203.0.113.1/24 dev br-dis
ip netns exec "$P-gw" sysctl -qw net.ipv4.ip_forward=1
while read -r n addr side delay; do
  ip netns add "$P-$n"
  ip -n "$P-gw" link add "v-$n" type veth peer name eth0 netns "$P-$n"
  # TSO/GRO birleşik çerçeve üretir; paket boyutları gerçekçi kalsın diye sınırlanır.
  ip -n "$P-gw" link set "v-$n" gso_max_segs 1; ip -n "$P-$n" link set eth0 gso_max_segs 1
  ip -n "$P-gw" link set "v-$n" master br-$side up
  ip -n "$P-$n" addr add "$addr/24" dev eth0; ip -n "$P-$n" link set eth0 up; ip -n "$P-$n" link set lo up
  ip -n "$P-$n" route add default via "${addr%.*}.1"
  if [ "$side" = dis ]; then ip netns exec "$P-$n" tc qdisc add dev eth0 root netem delay "${delay}ms" "$((delay / 5))ms"; fi
done <<<"$NS"

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=lab.test -keyout "$TMP/key.pem" -out "$TMP/cert.pem" 2>/dev/null
ip netns exec "$P-gw" python3 "$HERE/yakala.py" br-dis "$OUT/trafik.pcap" >"$OUT/yakalama.txt" 9>&- & CAP=$!
while read -r n addr side _; do
  if [ "$side" = dis ]; then ip netns exec "$P-$n" python3 "$HERE/sunucu.py" "$addr" "$TMP/cert.pem" "$TMP/key.pem" 9>&- & fi
done <<<"$NS"
sleep 5
CLIENTS=()
while read -r n _ side _; do
  if [ "$side" = ic ]; then ip netns exec "$P-$n" python3 "$HERE/istemci.py" "$CONF" "$n" "$OUT/etiket_$n.jsonl" 9>&- & CLIENTS+=($!); fi
done <<<"$NS"
for p in "${CLIENTS[@]}"; do wait "$p"; done  # bir istemci bile hata verirse koşu başarısız sayılır
sleep 2; kill -TERM "$CAP"; wait "$CAP"
if [ "$CONF" != "$OUT/senaryo.json" ]; then cp "$CONF" "$OUT/senaryo.json"; fi
cat "$OUT/yakalama.txt"
