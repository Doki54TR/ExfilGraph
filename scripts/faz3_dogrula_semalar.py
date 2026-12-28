"""Faz 3 rapor şablonunu ve beklenen sonuç iskeletini denetler. Yalnızca standart kütüphane; saniyeden kısa sürer.

    python scripts/faz3_dogrula_semalar.py                                             # şablon + iskelet
    python scripts/faz3_dogrula_semalar.py --sonuc reports/faz3/havuz_v2_2s/sonuclar.json   # gerçek sonuç dosyasının biçimi

İskeletin biçimi, Faz 2'nin gerçek `sonuclar.json` dosyasıyla karşılaştırılır. İskelette hiç sayı bulunamaz.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/faz3_raporu.md"
SKELETON = ROOT / "reports/faz3/sonuclar_beklenen_ornek.json"
REFERENCE = ROOT / "reports/faz2/sonuclar.json"
MANIFEST = ROOT / "configs/havuz_v2_2s.json"

PENDING = "BEKLİYOR"
KINDS = ("exfil_tls", "exfil_quic", "exfil_doh")
# İçeriği veriye bağlı alanlar: anahtarları koşudan koşuya değişir, biçim kıyasına girmez.
OPEN_FIELDS = {"features", "masks", "dropped", "risky_masks", "yanlis_alarm_siniflari", "xgb", "gnn"}
# Bölüm başlığı -> tablosunda baştan dolu olan sütun sayısı; kalan hücreler ölçüme kadar BEKLİYOR kalır.
TABLES = {"1. Havuz": 2, "2. Senaryo denetimi": 2, "3. Test sonuçları (eşik `val`den, %0,05 bütçe)": 1,
          "Türe göre yakalama (seçilen model)": 1, "Yanlış alarmların kaynağı": 2}
HEADINGS = ["Sonuç", *TABLES, "4. Yorumlama kuralları (sonuç görülmeden yazıldı)", "5. Açıklanabilirlik", "6. Sınırlar"]
MODELS = ("XGBoost `pair`", "XGBoost `session`", "Lojistik `pair`", "MLP `pair`", "GNN `pair`", "GNN `session`")


def shape(node, key: str = ""):
    """Değerlerden bağımsız biçim: sözlük anahtarları ve liste uzunlukları."""
    if key in OPEN_FIELDS:
        return "açık"
    if key == "olaylar":
        kinds: dict = {}  # tür -> birbirinden farklı biçimler; koşu adları ve sayısı havuza göre değişir
        for name, event in node.items():
            forms = kinds.setdefault(name.rsplit("/", 1)[-1], [])
            if shape(event) not in forms:
                forms.append(shape(event))
        return kinds
    if key == "bolme":
        return sorted(node)
    if isinstance(node, dict):
        return {k: shape(v, k) for k, v in node.items()}
    if isinstance(node, list):
        return [shape(v) for v in node]
    return "değer"


def differences(expected, actual, path: str = "") -> list[str]:
    if isinstance(expected, dict) and isinstance(actual, dict):
        found = [f"eksik alan: {path}{k}" for k in expected if k not in actual]
        found += [f"fazla alan: {path}{k}" for k in actual if k not in expected]
        return found + [d for k in expected if k in actual for d in differences(expected[k], actual[k], f"{path}{k} > ")]
    if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        return [d for i, (e, a) in enumerate(zip(expected, actual)) for d in differences(e, a, f"{path}[{i}] > ")]
    return [] if expected == actual else [f"biçim farklı: {path.removesuffix(' > ')}"]


def leaves(node, path: str = ""):
    if isinstance(node, (dict, list)):
        for k, v in node.items() if isinstance(node, dict) else enumerate(node):
            yield from leaves(v, f"{path} > {k}" if path else str(k))
    else:
        yield path, node


def check_result(result: dict, reference: dict, manifest: dict) -> list[str]:
    """Biçim, koşu bölmesi ve olay adları. İskelet için de gerçek sonuç için de geçerlidir."""
    errors = differences(shape(reference), shape(result))
    if errors:
        return errors
    planned = {s: [r["ad"] for r in manifest["kosular"] if r["bolme"] == s] for s in ("train", "val", "test")}
    if result["bolme"] != planned:
        errors.append("bolme, liste dosyasıyla aynı değil")
    leaking = {r["ad"] for r in manifest["kosular"] if r["sizinti"]}
    for model, parts in result["sonuclar"].items():
        for name, part in parts.items():
            split = name.split("_")[0]
            if split in ("val", "test"):
                events = {f"{run}/{kind}" for run in planned[split] if run in leaking for kind in KINDS}
                if set(part["olaylar"]) != events:
                    errors.append(f"olay listesi plandan farklı: {model} > {name}")
    return errors


def check_skeleton(skeleton: dict, reference: dict, manifest: dict) -> list[str]:
    errors = check_result(skeleton, reference, manifest)
    if PENDING not in str(skeleton.get("uyari")):
        errors.append(f"uyari alanı {PENDING} içermeli")
    for path, value in leaves({k: v for k, v in skeleton.items() if k not in ("uyari", "bolme")}):
        if value not in (None, PENDING) and not re.fullmatch(r"secim > (pair|session) > level", path):
            errors.append(f"iskelette ölçülmemiş değer var: {path} = {value!r}")
    return errors


def sections(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {"": []}
    name = ""
    for line in text.splitlines():
        if match := re.match(r"#{2,3} (.+)", line):
            name = match[1].strip()
            found[name] = []
        else:
            found[name].append(line)
    return found


def table_rows(lines: list[str]) -> list[list[str]]:
    # \| ve |SHAP| gibi hücre içi çizgiler yalnızca tablo dışı satırlarda geçer.
    return [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines if line.startswith("|")]


def check_report(text: str, has_results: bool) -> list[str]:
    """Bekleyen şablonda ölçüm yazılamaz; doldurulmuş rapor ancak gerçek sonuç dosyası varsa geçerlidir."""
    parts = sections(text)
    present = [h for h in parts if h in HEADINGS]
    errors = [f"eksik bölüm: {h}" for h in HEADINGS if h not in parts]
    if not errors and present != HEADINGS:
        errors.append("bölüm sırası değişmiş")
    pending = f"**Durum: {PENDING}.**" in text
    if not pending and not has_results:
        errors.append("rapor doldurulmuş görünüyor ama reports/faz3/<havuz>/sonuclar.json yok")
    for heading, fixed in TABLES.items():
        rows = table_rows(parts.get(heading, []))
        if len(rows) < 3:
            errors.append(f"tablo yok: {heading}")
            continue
        if len({len(r) for r in rows}) != 1:
            errors.append(f"sütun sayısı tutarsız: {heading}")
        if pending:
            errors += [f"ölçülmemiş hücre dolu: {heading} > {r[0]} = {c!r}" for r in rows[2:] for c in r[fixed:] if c != PENDING]
    listed = [r[0] for r in table_rows(parts.get(list(TABLES)[2], []))[2:]]
    errors += [f"model satırı eksik: {m}" for m in MODELS if m not in listed]
    if pending:
        errors += [f"sonuç maddesi dolu: {line}" for line in parts.get("Sonuç", []) if line.startswith("- ") and not line.endswith(PENDING)]
    return errors


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sonuc", type=Path, help="gerçek sonuclar.json; verilirse yalnızca onun biçimi denetlenir")
    parser.add_argument("--liste", type=Path, default=MANIFEST)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    reference, manifest = read_json(REFERENCE), read_json(args.liste)
    if args.sonuc:
        result = read_json(args.sonuc)
        checks = {args.sonuc.name: check_result(result, reference, manifest)}
        if PENDING in str(result.get("uyari")):
            checks[args.sonuc.name].append("bu dosya iskelet, gerçek sonuç değil")
    else:
        has_results = any((ROOT / "reports/faz3").glob("*/sonuclar.json"))
        checks = {REPORT.name: check_report(REPORT.read_text(encoding="utf-8"), has_results),
                  SKELETON.name: check_skeleton(read_json(SKELETON), reference, manifest)}
    for name, errors in checks.items():
        print(f"{name}: {'GEÇTİ' if not errors else f'{len(errors)} HATA'}")
        for error in errors[:20]:
            print(f"  - {error}")
    return int(any(checks.values()))


if __name__ == "__main__":
    sys.exit(main())
