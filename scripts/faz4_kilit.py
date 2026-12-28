"""Kapanmış veri, önbellek, senaryo ve sonuç dosyalarının SHA-256 kilidi. Yalnızca standart kütüphane.

    python scripts/faz4_kilit.py             # listeyi bir kez oluşturur; varsa üzerine yazmaz
    python scripts/faz4_kilit.py --dogrula   # değişen, silinen ve sonradan eklenen dosyaları bildirir
"""
import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "reports/faz4/kilit_sha256.json"
FOLDERS = ("data/synthetic/havuz_v2_2s", "data/processed/faz2", "reports/faz2", "reports/faz3")
FILES = (*(f"src/exfilgraph/{n}.py" for n in ("flows", "graph", "alt_edges", "history", "analysis", "labels", "verify")),
         "sim/senaryo_uret.py", "sim/senaryo_v2.py", "configs/havuz.json", "configs/havuz_v2.json", "configs/havuz_v2_2s.json",
         "reports/faz2_raporu.md", "reports/faz3_raporu.md")


def digest(path: Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def locked_files(root: Path, folders=FOLDERS, files=FILES) -> list[str]:
    inside = [p.relative_to(root).as_posix() for f in folders for p in (root / f).rglob("*") if p.is_file()]
    return sorted([*inside, *(f for f in files if (root / f).is_file())])


def snapshot(root: Path, folders=FOLDERS, files=FILES) -> dict[str, str]:
    names = locked_files(root, folders, files)
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(names, pool.map(lambda n: digest(root / n), names)))


def compare(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    return ([f"silinmiş: {n}" for n in expected if n not in actual] + [f"eklenmiş: {n}" for n in actual if n not in expected]
            + [f"değişmiş: {n}" for n in expected if n in actual and expected[n] != actual[n]])


def pcap_errors(root: Path, hashes: dict[str, str]) -> list[str]:
    """Kilitlenen PCAP, üretim sırasında `ozet.json`a yazılan özetle aynı olmalı."""
    return [n for n in hashes if n.endswith("trafik.pcap.gz") and hashes[n] !=
            json.loads((root / n).with_name("ozet.json").read_text(encoding="utf-8"))["pcap_gz_sha256"]]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dogrula", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if not args.dogrula and LOCK.exists():
        raise SystemExit(f"{LOCK} zaten var; kilit yenilenmez. Denetim için --dogrula kullanın.")
    hashes = snapshot(ROOT)
    if args.dogrula:
        errors = compare(json.loads(LOCK.read_text(encoding="utf-8"))["dosyalar"], hashes)
    else:
        missing = [f for f in FILES if f not in hashes] + [f for f in FOLDERS if not any(n.startswith(f + "/") for n in hashes)]
        errors = [f"bulunamadı: {f}" for f in missing] + [f"ozet.json ile uyuşmuyor: {n}" for n in pcap_errors(ROOT, hashes)]
        if not errors:
            LOCK.parent.mkdir(parents=True, exist_ok=True)
            LOCK.write_text(json.dumps({"klasorler": FOLDERS, "dosyalar": hashes}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(hashes)} dosya: {'TAMAM' if not errors else f'{len(errors)} SORUN'}")
    print("\n".join(errors[:50]))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
