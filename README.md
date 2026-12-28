# ExfilGraph

TLS 1.3, DoH ve QUIC trafiğinde yavaş veri sızıntısını, içeriği açmadan, cihaz-hedef graflarıyla tespit etmeyi amaçlayan araştırma projesi.

- **Durum:** Faz 1-4 tamamlandı, Faz 5 ölçümleri yapıldı (28.12.2026). Donmuş model yeni 24 koşuda (`havuz_v2_p7`) 72 sızıntı olayının 63'ünü yakaladı: **%95 olay recall'u hedefi tutmadı.** FPR'nin nokta tahmini (%0,046) hedefte, ama kanıtlanmadı. Final raporu: [`reports/final_raporu.md`](reports/final_raporu.md). Teslim listesi: [`docs/07_faz5_teslim_listesi.md`](docs/07_faz5_teslim_listesi.md)
- **Boşluk iddiası:** Kim, Lee ve Sohn'un (2026) incelediği 53 çalışma içinde, TLS 1.3/DoH/QUIC üzerinden veri sızıntısını cihaz-hedef grafı ve zamansal GNN ile ele alan bir çalışma yoktur. Veri sızıntısına ayrılan tek çalışma (P05) KMIP üzerindedir ve GNN kullanmaz.
- **Yanlış alarm hedefi:** en çok %0,05 FPR; cihaz başına günlük yanlış alarm sayısıyla birlikte raporlanır. Gerekçe: [`docs/00_proje_baglami.md`](docs/00_proje_baglami.md)
- **Ana veri:** kendi yalıtılmış simülasyonumuz. Açık veri setleri yalnızca referanstır.

## Raporlar

| Faz | Rapor | Durum |
|---|---|---|
| 1 | [`faz1_ozet_raporu.md`](reports/faz1_ozet_raporu.md) | Tamam |
| 2 | [`faz2_raporu.md`](reports/faz2_raporu.md) | Tamam (`v1`, 10/10 koşu) |
| 3 | [`faz3_hazirlik_raporu.md`](reports/faz3_hazirlik_raporu.md) | Senaryo `v2` ve pilot tamam |
| 3 | [`faz3_durum_ve_alternatif_plan.md`](reports/faz3_durum_ve_alternatif_plan.md) | Üretim öncesi durum, yük ölçümü ve plan (23.12.2026) |
| 3 | [`faz3_beklenen_cikti_semasi.md`](reports/faz3_beklenen_cikti_semasi.md) | Beklenen dosyalar ve kurallar |
| 3 | [`faz3_raporu.md`](reports/faz3_raporu.md) | Tamam (`v2`, 34/34 koşu) |
| 4 | [`faz4_raporu.md`](reports/faz4_raporu.md) | Tamam (P0-P7). A modeli istisnayla kabul edilip donduruldu; GNN A'yı geçmedi; yeni veride olay recall'u hedefi tutmadı |
| 5 | [`faz5_raporu.md`](reports/faz5_raporu.md) | Ölçümler tamam; kaçınma ve hız hedefleri tutmadı |
| Final | [`final_raporu.md`](reports/final_raporu.md) | Bütün fazların özeti ve sınırlar |
| Genel | [**PDF**](reports/ExfilGraph_Genel_Rapor.pdf) · [kaynak](reports/genel_rapor.md) | Makale biçiminde genel rapor |

## Eldeki kanıt ve sınırları

| | `v1` havuzu | `v2` havuzu (`havuz_v2_2s`) | P7 doğrulaması (`havuz_v2_p7`) |
|---|---|---|---|
| Veri | 10 koşu, 6'şar saat | 34 koşu, 2'şer saat | 24 yeni koşu, 1'er saat |
| Test edilen sızıntı olayı | 6 | 72 | 72 |
| Sonuç | XGBoost `pair`: kenar recall'u 1,00, FPR %0,041 | XGBoost `session`: kenar recall'u 0,738, 71/72 olay, FPR %0,032 | Donmuş A (XGBoost `session` + skor birikimi): kenar recall'u 0,709, 63/72 olay (DoH 24/24, TLS 21/24, QUIC 18/24), FPR %0,046 |
| İstatistiksel güç | Olay recall'unun %95 alt sınırı ~%54; FPR üst sınırı %0,105. **Hedef kanıtlanmadı** | Olay recall'unun alt sınırı %92,5; FPR üst sınırı %0,051. **Hedef kanıtlanmadı** | Olay recall'u %77,6-94,1: **hedef tutmadı**. FPR üst sınırı %0,080: **kanıtlanmadı** |
| DoH tüneli | Kendi bağlantısını açar; `session` düzeyi bu varsayıma bağlı | Meşru sorgularla aynı bağlantı | `v2` ile aynı |
| Sızıntı aralığı | Görece düzenli | Düzensiz (log-normal) | `v2` ile aynı |
| Koşu başına zor negatif | 2 | 10 | 10 |

`v1` ve `v2` sütunlarındaki modeller kendi `val` koşularıyla seçildi; P7'deki model Faz 4'te donduruldu ve bir kez çalıştırıldı. `v2` ile P7 farklı model ve koşu süresi kullanır, birebir karşılaştırılamaz.

Bütün veri kendi simülasyonumuzdandır, gerçek ağ için kanıt değildir. GNN `v1` ve `v2` havuzlarında taban çizgileri geçemedi; P7'de denenmedi.

### P7, donmuş model ve eşik: kullanım sınırları

- **P7 artık görülmüş veridir.** 63 / 72 sonucu yalnızca P6'da dondurulan model ve eşik için geçerlidir. P7'ye bakılarak değiştirilen bir model ya da eşik P7'de yeniden doğrulanmış sayılmaz; bunun için yeni veri gerekir.
- **Model A istisnayla kabul edildi.** P3 ölçütünü geçmedi: yanlış alarm sınırı (12) üç tohumun ikisinde 1 aşıldı.
- **Eşik 0,818 bir olasılık değildir.** Log-odds ölçeğindedir ve yalnızca bu modelin birikimli skoru içindir; başka modele, ağa ya da yanlış alarm bütçesine taşınamaz. Kod kayıtlı tam değeri (0,81778) kullanır. Eşik P7'ye göre değiştirilmedi.
- **TLS/QUIC tespiti yanıt boyutuna bağlıdır** ve P7'de kaçan 9 olayın hepsi bu iki türdendir.

### Faz 5: kaçınma, hız ve kapsam

- **Kaçınmaya dayanıklı değil:** sunucu yanıtlarına eklenen 100 bayta kadar dolgu, yakalanan TLS/QUIC olaylarını 39'dan ortalama 4'e düşürdü (48 olay). DoH 24 / 24 kaldı. Bu, kayıtlı akış tablolarında yaklaşık bir duyarlılık testidir; **kesin kanıt değildir.**
- **Gerçek zamanlı değil:** 1 saatlik tabloda çıkarım 85 ms (hedef 50 ms), özellik hesabı dahil ~25 sn.
- **Docker/FastAPI paketlemesi kapsam dışıdır.**

## Klasörler

| Klasör | İçerik |
|---|---|
| `docs/` | Bağlam, ortam, veri seti analizi, etiket şeması, özellik sözlüğü, simülasyon planı, Faz 2 ön hazırlığı, senaryo `v2`, Faz 4 planı, Faz 5 teslim listesi, teslim kapsamı |
| `configs/` | Etiket eşlemesi; havuz, pilot ve deneme listeleri |
| `src/exfilgraph/` | Etiketleme, akış çıkarımı, graf kurulumu, koşu denetimi; Faz 2 için alternatif kenarlar, uzun geçmiş, öznitelik analizi |
| `sim/` | Yalıtılmış trafik laboratuvarı ve havuz üreticisi (WSL) |
| `scripts/`, `tests/` | Kurulum, GPU ölçümü, Faz 1 doğrulaması, model eğitimi, Faz 3 şema denetimi, Faz 4 kilidi ve deneyleri, Faz 5 ölçümleri; birim testleri |
| `data/` | Ham, ara, işlenmiş ve sentetik veri; **teslime dahil değil** ([`docs/08_veri_ve_kapsam.md`](docs/08_veri_ve_kapsam.md)) |
| `reports/`, `notebooks/` | Raporlar; not defterleri (henüz boş) |

WSL Ubuntu'da, proje klasöründen:

```bash
bash scripts/ortam_kur.sh                  # bir kez; ortam ~/exfilgraph/.venv içine kurulur
PY=~/exfilgraph/.venv/bin/python
bash scripts/test_paralel.sh               # bütün testler, beş parça aynı anda
$PY scripts/faz1_dogrula.py                # CTU-13 ve pilot koşusu
$PY scripts/faz2_oznitelik.py configs/havuz.json   # Faz 2 ön analizi, yalnızca train
$PY scripts/faz3_dogrula_semalar.py        # Faz 3 raporu ve sonuç iskeleti
$PY scripts/faz4_kilit.py --dogrula        # kapanmış veri ve sonuçlar değişmiş mi
$PY scripts/faz4_p7.py --sinama            # donmuş model P6 skorlarını aynen veriyor mu
```

Veri havuzunu üretmek için (PowerShell; yarıda kesilirse aynı komut devam eder):

```powershell
powershell -ExecutionPolicy Bypass -File sim\baslat.ps1 configs/havuz.json -Paralel 3
```

`v2` listesi `configs/havuz_v2_2s.json` ve P7 listesi `configs/havuz_v2_p7_dogrulama.json` üretildi ve **kapandı**; yeniden üretilmez. Geçici dosyalar OneDrive dışında, WSL'de `/var/tmp/exfilgraph` altında tutulur. Yük ölçümü: [`faz3_durum_ve_alternatif_plan.md`](reports/faz3_durum_ve_alternatif_plan.md).

## Lisans

Kod ve belgeler [MIT](LICENSE) lisanslıdır. Açık veri setleri ve makale kendi lisanslarına tabidir ve teslime dahil değildir.
