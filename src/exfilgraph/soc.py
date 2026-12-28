"""Alarm başına Türkçe SOC özeti: sabit şablon, dil modeli yok (docs/06_faz4_plani.md, bölüm 12).

Metin yalnızca kenarın ölçülen değerlerini ve modelin katkılarını kullanır; etiket hiçbir yerde okunmaz.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

CHANNEL_NAMES = {"ch_tls": "TLS", "ch_doh": "DoH", "ch_quic": "QUIC", "ch_other": "diğer"}


def number(x: float, digits: int = 3) -> str:
    """Türkçe yazım: ondalık virgül, binlik nokta."""
    if x and abs(x) < 1:
        text = f"{x:.{digits}g}"
    else:
        text = f"{x:,.{0 if abs(x) >= 100 or float(x).is_integer() else 1}f}"
    return text.translate(str.maketrans(",.", ".,"))


def size(x: float) -> str:
    for unit, scale in (("MB", 1e6), ("KB", 1e3)):
        if abs(x) >= scale:
            return f"{number(x / scale)} {unit}"
    return f"{number(x)} bayt"


def percent(x: float) -> str:
    return f"%{number(100 * x)}"


def seconds(x: float) -> str:
    return f"{number(x)} sn"


def windows(x: float) -> str:
    return f"{number(x)} pencere"


# özellik -> (okunur ad, yazım). Modele girebilecek her özelliğin karşılığı vardır; test denetler.
PHRASES = {
    "n_sessions": ("oturum sayısı", number), "bytes_up": ("giden veri", size), "bytes_down": ("gelen veri", size),
    "uplink_ratio": ("giden verinin payı", percent), "pkts_up": ("giden paket sayısı", number), "pkts_down": ("gelen paket sayısı", number),
    "size_up_mean": ("ortalama giden paket boyutu", size), "size_up_std": ("giden paket boyutundaki değişkenlik", size),
    "size_down_mean": ("ortalama gelen paket boyutu", size), "size_down_std": ("gelen paket boyutundaki değişkenlik", size),
    "iat_mean": ("paketler arası ortalama süre", seconds), "iat_std": ("paketler arası sürenin değişkenliği", seconds),
    "session_dur_mean": ("oturumun pencere içindeki süresi", seconds), "active_span": ("etkin süre", seconds),
    "rate_up": ("giden hız (sn başına)", size), "n_bursts": ("gönderim patlaması sayısı", number),
    "periodicity": ("gönderim düzenliliği (0-1)", number), "is_new_edge": ("oturumun yeni olması (1: evet)", number),
    "edge_age": ("oturumun yaşı", windows), "hist_bytes_up": ("oturumun önceki pencerelerdeki giden verisi", size),
    "hist_presence": ("oturumun önceki pencerelerde görülme oranı", percent),
    "ch_tls": ("TLS kanalının payı", percent), "ch_doh": ("DoH kanalının payı", percent),
    "ch_quic": ("QUIC kanalının payı", percent), "ch_other": ("diğer kanalların payı", percent),
    "long_n_bursts": ("son 1 saatteki gönderim patlaması sayısı", number), "long_periodicity": ("son 1 saatteki gönderim düzenliliği (0-1)", number),
    "long_interval": ("son 1 saatte iki gönderim arasındaki ortanca süre", seconds), "long_bytes_up": ("oturumun son 1 saatteki giden verisi", size),
    "long_presence": ("oturumun son 1 saatte etkin olduğu pencere oranı", percent), "long_trend": ("giden verinin eğilimi (log2/pencere)", number),
    "out_degree": ("cihazın konuştuğu hedef sayısı", number), "new_dst": ("cihazın ilk kez konuştuğu hedef sayısı", number),
    "dst_entropy": ("cihazın trafiğinin hedeflere dağılımı (bit)", number), "host_bytes_up": ("cihazın toplam giden verisi", size),
    "host_uplink_ratio": ("cihaz genelinde giden verinin payı", percent), "host_sessions": ("cihazın toplam oturum sayısı", number),
    "up_vs_history": ("cihazın giden verisinin kendi geçmiş ortancasına oranı (log2)", number),
    "in_degree": ("hedefle konuşan iç cihaz sayısı", number), "dst_bytes_up": ("hedefin aldığı toplam veri", size),
    "dst_uplink_ratio": ("hedef genelinde giden verinin payı", percent), "top_host_share": ("hedefe en çok gönderen cihazın payı", percent),
    "dst_age": ("hedefin ağda ilk görülmesinden bu yana geçen süre", windows)}


def channel(row: pd.Series) -> str:
    return max(CHANNEL_NAMES, key=lambda c: row[c])


def typical(table: pd.DataFrame) -> pd.DataFrame:
    """Kanal başına özellik ortancası: bütün kenarlar, etikete bakılmadan."""
    kinds = table[list(CHANNEL_NAMES)].idxmax(axis=1)
    return table[list(PHRASES)].astype(float).groupby(kinds).median()


def signed(x: float) -> str:
    return f"{x:+.2f}".replace(".", ",")


def reason(name: str, row: pd.Series, usual: pd.DataFrame, push: float) -> str:
    label, show = PHRASES[name]
    kind, value = channel(row), float(row[name])
    text = f"{label} " + ("ölçülemedi" if pd.isna(value) else show(value))
    normal = float("nan") if name.startswith("ch_") else float(usual.loc[kind, name])  # kanal payını kendi kanalıyla kıyaslamak anlamsız
    if not pd.isna(normal):
        text += f"; {CHANNEL_NAMES[kind]} trafiğinde tipik değer {show(normal)}"
    return f"{text} (katkı {signed(push)})"


def summary(row: pd.Series, top: pd.Series, usual: pd.DataFrame, score: float, threshold: float, window_s: int,
            past: int, past_share: float) -> str:
    """row: kenarın ham değerleri; top: özellik -> skora katkı (en büyükten küçüğe, yalnızca yükseltenler)."""
    kind = channel(row)
    begin, end = (datetime.fromtimestamp((row["w"] + k) * window_s, timezone.utc) for k in (0, 1))
    ratio = "" if pd.isna(row["uplink_ratio"]) else f", trafiğin {percent(row['uplink_ratio'])} kadarı giden yönde"
    text = [f"{begin:%d.%m.%Y %H:%M}-{end:%H:%M} UTC: {row['src_ip']} cihazı {row['dst_ip']} hedefine {CHANNEL_NAMES[kind]} üzerinden "
            f"{size(row['bytes_up'])} gönderdi, {size(row['bytes_down'])} aldı{ratio}.",
            f"Skor {signed(score)}, alarm eşiği {signed(threshold)} (log-odds; olasılık değildir)."]
    if len(top):
        text.append("Skoru en çok yükselten etkenler: " + " | ".join(f"{i}) {reason(n, row, usual, v)}" for i, (n, v) in enumerate(top.items(), 1)) + ".")
    if past:
        text.append(f"Aynı cihaz-hedef çiftinin son 1 saatteki {past} önceki penceresi de hesaba katıldı (ağırlığı {percent(past_share)}); "
                    "katkılar o pencereleri de içerir, yazılan değerler yalnızca bu pencerenindir.")
    elif kind != "ch_doh":
        text.append("Çiftin son 1 saatte önceki penceresi yok; karar yalnızca bu pencereye dayanıyor.")
    text.append("Hedef bir DNS çözümleyicisidir, verinin gerçek alıcısı bu trafikten görülemez; kontrol: cihazdaki DoH kullanan süreçler ve sorgu hacmi."
                if kind == "ch_doh" else "Kontrol: hedef, kurumca bilinen bir yedekleme ya da eşitleme hizmeti mi?")
    return " ".join(text)
