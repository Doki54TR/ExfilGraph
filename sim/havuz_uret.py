"""Kaldığı yerden devam edebilen veri havuzu üreticisi. WSL'de root olarak çalışır.

    python sim/havuz_uret.py configs/havuz.json [--paralel N] [--en-cok N] [--durum]

Her koşu WSL diskinde, /var/tmp/exfilgraph/ altında üretilir, uyku ve bütünlük denetiminden geçer, sonra tek adımda
data/synthetic/<havuz>/<koşu>/ altına taşınır. Orada ozet.json varsa koşu tamamdır; kesilen koşu bir sonraki çağrıda baştan üretilir.
"""
import argparse
import gzip
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "sim")]
import uyku  # noqa: E402
from senaryo_uret import scenario, to_json  # noqa: E402
from senaryo_v2 import scenario_v2  # noqa: E402

WORK = Path("/var/tmp/exfilgraph")  # OneDrive dışında: büyüyen PCAP'ler eşitlemeyi sürekli çalıştırıyordu
SCENARIOS = {"v1": scenario, "v2": scenario_v2}
MIN_FREE_GB = 5
MIB = 2**20


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def available_mib() -> int:
    with open("/proc/meminfo") as info:
        return next(int(line.split()[1]) // 1024 for line in info if line.startswith("MemAvailable"))


class MemoryWatch(threading.Thread):
    """Koşu boyunca WSL'deki boş belleği izler; paralel koşular aynı belleği paylaşır."""

    def __init__(self):
        super().__init__(daemon=True)
        self.start_mib = self.lowest = available_mib()
        self.series = [self.start_mib]  # 5 dakikada bir; zamanla düşüyorsa bellek sızıntısı vardır
        self.done = threading.Event()

    def run(self):
        tick = 0
        while not self.done.wait(5):
            free = available_mib()
            self.lowest = min(self.lowest, free)
            tick += 1
            if tick % 60 == 0:
                self.series.append(free)


class Pool:
    def __init__(self, manifest: Path):
        self.conf = json.loads(manifest.read_text(encoding="utf-8"))
        self.out = ROOT / "data" / "synthetic" / self.conf["ad"]
        self.runs = self.conf["kosular"]
        self.version = self.conf.get("senaryo", "v1")
        for field in ("ad", "tohum"):
            if len({r[field] for r in self.runs}) != len(self.runs):
                raise SystemExit(f"Yinelenen {field}: koşular bağımsız olmalı")

    def scenario_bytes(self, run: dict) -> bytes:
        return to_json(SCENARIOS[self.version](run["tohum"], self.conf["sure_s"], self.conf["yavaslik"], run["sizinti"])).encode()

    def finished(self, run: dict) -> dict | None:
        """Tamamlanmış koşunun özeti. Senaryo ya da dosya sonradan değiştiyse hata verir."""
        path = self.out / run["ad"]
        if not (path / "ozet.json").exists():
            return None
        summary = json.loads((path / "ozet.json").read_text(encoding="utf-8"))
        if summary["senaryo_sha256"] != digest(self.scenario_bytes(run)):
            raise SystemExit(f"{path}: senaryo bu veriden sonra değişmiş. Havuza yeni bir 'ad' verin.")
        if self.version != "v1" and "uyku_denetimi" not in summary:  # v1 bu denetimden önce üretildi
            raise SystemExit(f"{path}: uyku denetimi kaydı yok, koşu tamam sayılamaz.")
        if (path / "trafik.pcap.gz").stat().st_size != summary["pcap_gz_bayt"]:
            raise SystemExit(f"{path}: PCAP boyutu özetle uyuşmuyor, dosya bozulmuş.")
        return summary

    def produce(self, run: dict) -> str:
        final = self.out / run["ad"]
        for place in (WORK, self.out):
            place.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(place).free / 2**30
            if free < MIN_FREE_GB:
                raise RuntimeError(f"{place}: yalnızca {free:.1f} GB boş")
        work = WORK / self.conf["ad"] / f"{run['ad']}-{time.strftime('%Y%m%d-%H%M%S')}"
        work.mkdir(parents=True)
        data = work / "veri"
        (work / "senaryo.json").write_bytes(self.scenario_bytes(run))

        env = {**os.environ, "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}",
               "TMPDIR": str(work), "EG_ONEK": f"eg{self.runs.index(run) + 1}", "PYTHONDONTWRITEBYTECODE": "1"}
        clock = uyku.read_clock()
        memory = MemoryWatch()
        memory.start()
        began = time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
        try:
            with open(work / "lab.log", "wb") as log:
                subprocess.run(["bash", str(ROOT / "sim/lab.sh"), str(work / "senaryo.json"), str(data)],
                               env=env, stdout=log, stderr=log, check=True)
        except subprocess.CalledProcessError as err:
            tail = (work / "lab.log").read_text(errors="replace")[-600:]
            raise RuntimeError(f"laboratuvar {err.returncode} koduyla bitti; {work}/lab.log:\n{tail}") from err
        finally:
            memory.done.set()
        lab_s = time.clock_gettime(time.CLOCK_MONOTONIC_RAW) - began
        end = uyku.read_clock()
        sleep = uyku.check_sleep(clock, end, uyku.sleep_events(clock.windows, end.windows))

        # Ayrı süreç: bellek ölçümü temiz kalır, koşular arasında bellek birikmez.
        subprocess.run([sys.executable, "-W", "ignore", __file__, "--denetle", str(data)], check=True)
        summary = json.loads((data / "ozet.json").read_text(encoding="utf-8"))
        sleep["sure_sapmasi_s"] = uyku.check_duration(summary["sure_s"], self.conf["sure_s"])
        summary |= {"uyku_denetimi": sleep, "senaryo_surumu": self.version, "kosu": run["ad"], "tohum": run["tohum"], "bolme": run["bolme"],
                    "senaryo_sha256": digest(self.scenario_bytes(run)), "laboratuvar_s": round(lab_s),
                    "en_cok_bellek_artisi_mib": memory.start_mib - memory.lowest,
                    "en_az_bos_bellek_mib": memory.lowest, "bos_bellek_5dk_mib": memory.series}
        (data / "ozet.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

        staged = final.with_name(final.name + ".kismi")  # yarım kopya asla tamam sayılmaz
        shutil.copytree(data, staged, dirs_exist_ok=True, copy_function=shutil.copyfile)
        if digest((staged / "trafik.pcap.gz").read_bytes()) != summary["pcap_gz_sha256"]:
            raise RuntimeError(f"{staged}: kopya bozuk")
        staged.rename(final)
        shutil.rmtree(work)
        return (f"duvar saati sapması {sleep['duvar_saati_sapmasi_s']} sn, {summary['paket']} paket, {summary['oturum']} oturum, "
                f"{summary['pcap_gz_bayt'] / MIB:.0f} MiB, {summary['graflar']}")


def verify_in_place(data: Path) -> None:
    """Koşuyu denetler; özet ve etiketli akışları yazar, PCAP'i sıkıştırır."""
    from exfilgraph.verify import verify_run

    began = time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
    raw = data / "trafik.pcap"
    packed = data / "trafik.pcap.gz"
    with open(raw, "rb") as src, gzip.GzipFile(packed, "wb", compresslevel=6, mtime=0) as dst:
        shutil.copyfileobj(src, dst, MIB)
    raw_bytes = raw.stat().st_size
    raw.unlink()  # denetim bundan sonra saklanacak olan sıkıştırılmış dosyayı okur
    short = json.loads((data / "senaryo.json").read_text(encoding="utf-8"))["sure_s"] < 600
    flows, summary = verify_run(data, (15, 60) if short else (300, 3600))
    flows.attrs = {}
    flows.to_parquet(data / "akislar.parquet", index=False)
    summary |= {"pcap_bayt": raw_bytes, "pcap_gz_bayt": packed.stat().st_size,
                "pcap_gz_sha256": digest(packed.read_bytes()), "denetim_s": round(time.clock_gettime(time.CLOCK_MONOTONIC_RAW) - began),
                "denetim_bellek_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}
    (data / "ozet.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")


def status(pool: Pool) -> bool:
    totals: dict[str, list[int]] = {}
    complete = True
    for run in pool.runs:
        s = pool.finished(run)
        complete &= s is not None
        if s is None:
            print(f"{run['ad']:10} {run['bolme']:6} BEKLİYOR")
            continue
        g = next(iter(s["graflar"].values()))
        print(f"{run['ad']:10} {run['bolme']:6} TAMAM  {s['paket']:>9} paket  {g['pozitif_kenar']:>4}/{g['kenar']} pozitif kenar")
        t = totals.setdefault(run["bolme"], [0, 0])
        t[0] += g["pozitif_kenar"]
        t[1] += g["kenar"]
    for split, (pos, n) in totals.items():
        print(f"  {split}: {n} kenar, {pos} pozitif (%{100 * pos / n:.2f})")
    return complete


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("liste", type=Path, nargs="?")
    parser.add_argument("--paralel", type=int, default=1, help="aynı anda çalışacak laboratuvar sayısı")
    parser.add_argument("--en-cok", type=int, help="bu çağrıda en çok kaç koşu üretilsin")
    parser.add_argument("--durum", action="store_true", help="üretmeden ilerlemeyi göster")
    parser.add_argument("--denetle", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.denetle:
        verify_in_place(args.denetle)
        return 0
    pool = Pool(args.liste)
    if args.durum:
        status(pool)
        return 0
    if os.geteuid() != 0:
        raise SystemExit("Ağ ad alanları için root gerekir.")
    todo = [r for r in pool.runs if pool.finished(r) is None][:args.en_cok]
    print(f"{len(pool.runs)} koşudan {len(todo)} tanesi üretilecek, aynı anda {args.paralel}", flush=True)

    def guarded(run):
        print(f"[{time.strftime('%H:%M:%S')}] {run['ad']} başladı", flush=True)
        try:
            result = pool.produce(run)
            print(f"[{time.strftime('%H:%M:%S')}] {run['ad']} TAMAM: {result}", flush=True)
            return True
        except Exception as err:  # bir koşunun hatası diğerlerini durdurmaz, ama çıkış koduna yansır
            print(f"[{time.strftime('%H:%M:%S')}] {run['ad']} HATA: {err}", file=sys.stderr, flush=True)
            return False

    with ThreadPoolExecutor(args.paralel) as workers:
        ok = all(list(workers.map(guarded, todo)))
    status(pool)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
