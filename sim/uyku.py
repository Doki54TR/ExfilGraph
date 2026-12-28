"""Uyku ve duvar saati denetimi (sürüm 2, docs/05_faz3_senaryo_v2.md).

Bilgisayar uyuyunca sanal makine saatiyle birlikte donar: PCAP'te boşluk görünmez, `verify.py` bunu
yakalayamaz. Bu yüzden Windows'un kendi saati ve Kernel-Power kayıtları okunur. Okunamazsa koşu
reddedilir; uyumadığı kanıtlanamayan koşu tamam sayılmaz.
"""
import subprocess
import time
from dataclasses import dataclass

VERSION = 2
MAX_DEVIATION_S = 15
POWERSHELL = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
SLEEP_EVENTS = {42: "uykuya giriş", 107: "uykudan dönüş", 506: "modern beklemeye giriş", 507: "modern beklemeden çıkış"}


class SleepError(RuntimeError):
    """Koşu sırasında uyku ya da saat sapması var veya olmadığı kanıtlanamıyor."""


@dataclass(frozen=True)
class Clock:
    windows: float  # Unix saniyesi, Windows'tan
    raw: float      # CLOCK_MONOTONIC_RAW; yakalama damgaları da bu saatten türer (ortak.now)


def _powershell(script: str) -> tuple[list[str], float]:
    """(çıktı satırları, ilk satırın geldiği andaki ham saat)"""
    with subprocess.Popen([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", script], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        first = proc.stdout.readline()
        raw = time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
        text = (first + proc.stdout.read()).decode("utf-8", "replace")
    if proc.returncode != 0:
        raise SleepError(f"Windows denetimi çalışmadı (kod {proc.returncode}): {text.strip()[:300]}")
    return text.split("\n"), raw


def read_clock() -> Clock:
    lines, raw = _powershell("[Console]::Out.WriteLine([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds())")
    return Clock(int(lines[0]) / 1000, raw)


def sleep_events(begin: float, end: float) -> list[dict]:
    """[begin, end] (Windows Unix saniyesi) içindeki uyku ve uyanma kayıtları."""
    lines, _ = _powershell(f"""
$ErrorActionPreference = 'Stop'
$a = [DateTimeOffset]::FromUnixTimeMilliseconds({int(begin * 1000)}).LocalDateTime
$b = [DateTimeOffset]::FromUnixTimeMilliseconds({int(end * 1000) + 1}).LocalDateTime
try {{
  if ((Get-WinEvent -LogName System -MaxEvents 1 -Oldest).TimeCreated -gt $a) {{ 'Olay kaydi kosuyu kapsamiyor'; exit 4 }}
  $e = @(Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-Kernel-Power'; Id={','.join(map(str, SLEEP_EVENTS))}; StartTime=$a; EndTime=$b}})
}} catch {{
  if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') {{ $e = @() }} else {{ $_.FullyQualifiedErrorId; exit 3 }}
}}
foreach ($x in $e) {{ 'OLAY {{0}} {{1}}' -f $x.Id, ([DateTimeOffset]$x.TimeCreated).ToUnixTimeMilliseconds() }}
'BITTI {{0}}' -f $e.Count
""")
    rows = [line.split() for line in lines if line.strip()]
    events = [{"id": int(r[1]), "zaman": int(r[2]) / 1000} for r in rows if r[0] == "OLAY"]
    if not rows or rows[-1] != ["BITTI", str(len(events))]:
        raise SleepError(f"Kernel-Power çıktısı eksik: {lines[:3]}")
    return sorted(events, key=lambda e: e["zaman"])


def check_sleep(begin: Clock, end: Clock, events: list[dict]) -> dict:
    """Uyku kaydı varsa ya da yakalama saati Windows saatinden saptıysa hata verir."""
    wall, lab = end.windows - begin.windows, end.raw - begin.raw
    if events:
        text = ", ".join(f"{e['id']} ({SLEEP_EVENTS[e['id']]}) {time.strftime('%d.%m %H:%M:%S', time.localtime(e['zaman']))}"
                         for e in events[:4])
        raise SleepError(f"koşu sırasında {len(events)} uyku/uyanma kaydı var: {text}")
    if abs(wall - lab) > MAX_DEVIATION_S:
        raise SleepError(f"yakalama saati duvar saatinden {wall - lab:+.1f} sn sapmış (sınır {MAX_DEVIATION_S})")
    return {"surum": VERSION, "windows_baslangic": begin.windows, "windows_bitis": end.windows,
            "duvar_saati_sapmasi_s": round(wall - lab, 3), "uyku_kaydi": 0}


def check_duration(captured_s: float, planned_s: float) -> float:
    """Yakalanan süre planlanandan saparsa hata verir; sapmayı döndürür."""
    deviation = captured_s - planned_s
    if abs(deviation) > MAX_DEVIATION_S:
        raise SleepError(f"yakalama {captured_s:.1f} sn sürdü, plan {planned_s} sn (sınır {MAX_DEVIATION_S})")
    return round(deviation, 1)
