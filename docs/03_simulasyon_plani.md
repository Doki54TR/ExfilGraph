# Simülasyon planı

Bu belge v1 senaryosunu anlatır. v2 senaryosu ve uyku denetimi: `05_faz3_senaryo_v2.md`.

Ana eğitim ve test havuzu bu laboratuvardan gelir (karar: `00_veri_seti_analizi.md`).

## Topoloji

```
12 iç cihaz (10.10.0.0/24) ── ağ geçidi + yakalama ── 17-19 dış hedef (203.0.113.0/24)
```

Her uç ayrı bir Linux ağ ad alanıdır. Mininet de aynı mekanizmayı kullanır; doğrudan kullanınca ek kurulum gerekmedi. Dış hedeflere 5-60 ms gecikme eklenir.

**Güvenlik:** Ad alanlarının internete rotası yoktur. İstemci laboratuvar dışı IP'yi reddeder. Gönderilen içerik rastgele bayttır, gerçek dosya okunmaz.

## Etkinlikler

| Etiket | Kanal | Davranış | Amacı |
|---|---|---|---|
| `benign_web` | TLS 1.3 | Küçük istek, büyük yanıt | Temel trafik |
| `benign_doh` | DoH | Kısa sorgular | Temel trafik |
| `benign_video` | QUIC | Büyük indirme | Temel trafik |
| `benign_yedekleme` | TLS 1.3 | Yoğun yükleme | **Zor negatif**: yüksek giden oran |
| `benign_telemetri` | TLS 1.3 | Düzenli küçük gönderim | **Zor negatif**: periyodik, uzun oturum |
| `benign_kisisel_senkron` | TLS 1.3 ya da QUIC | Tek cihaz, sonradan başlayan yükleme | **Zor negatif**: yeni ve tekil hedef |
| `exfil_tls` | TLS 1.3 | Tek uzun oturum, titreşim ve dolgu | Pozitif |
| `exfil_quic` | QUIC | Aynısı QUIC üzerinde | Pozitif |
| `exfil_doh` | DoH | QNAME içine kodlanmış veri, **paylaşılan meşru çözümleyici** | Pozitif, en zor durum |

## Rastgeleleştirme

`sim/senaryo_uret.py` her şeyi tohumdan türetir. Aynı tohum birebir aynı senaryoyu verir.

| Ne | Aralık |
|---|---|
| Cihaz IP'leri | 10.10.0.10-250 içinden 12 |
| Hedef IP'leri | 203.0.113.10-250; sızıntı ve meşru hedefler aynı havuzdan |
| Sızdıran cihazlar | 12 cihazdan 3 farklısı; her biri bir kanal (TLS, DoH, QUIC) |
| Video, yedekleme, kişisel senkron | 4-8, 3-5 ve 2 rastgele cihaz |
| Sızıntı penceresi | Başlangıç koşunun %10-55'i, süre %20-40'ı |
| Sızıntı hızı (yavaşlık 15) | TLS/QUIC: 30-120 sn'de bir 0,7-3,3 KB. DoH: 15-45 sn'de bir 60-140 bayt |
| Titreşim, dolgu | %20-80, 0-800 bayt |

Kişisel senkron da aynı pencere dağılımını kullanır; "sonradan başlama" tek başına sızıntıyı ele vermez. `tests/test_senaryo.py` rollerin tohumla değiştiğini, çok sayıda koşuda hiçbir cihaz ya da hedef IP'sinin yalnızca sızıntıya ait kalmadığını denetler.

Zaman damgaları hiçbir koşuda ölçeklenmez; saatler gerçekten beklenir. Yakalama ve istemciler ortak bir ham donanım saati kullanır (`ortak.now`), çünkü WSL'in sistem saati koşu sırasında geri alınabiliyor. Zamanlama işletim sistemine bağlı olduğundan aynı tohumun PCAP'leri bayt bayt aynı çıkmaz.

## Çalıştırma

Kurulum: `00_ortam_denetimi.md`. Sonra PowerShell'de, proje klasöründen:

```powershell
powershell -ExecutionPolicy Bypass -File sim\baslat.ps1 configs/duman.json -Paralel 3   # yaklaşık 2 dakikalık deneme
powershell -ExecutionPolicy Bypass -File sim\baslat.ps1 configs/havuz.json -Paralel 3   # asıl havuz
```

`baslat.ps1` çalıştığı sürece Windows'un uykuya geçmesini ve ekranın kapanmasını engeller; kalıcı güç ayarını değiştirmez. Bu bilgisayarda ekran boşta 5 dakikada kapanıyor ve Windows beklemeye geçiyor, bu yüzden betik önemli. **Kapağı kapatmayın, adaptörü takılı tutun.**

| `havuz_uret.py` seçeneği | İşlevi |
|---|---|
| `--paralel N` | Aynı anda N laboratuvar (ayrı ad alanları) |
| `--en-cok N` | Bu çağrıda en çok N koşu |
| `--durum` | Üretmeden ilerlemeyi göster |

Koşu WSL'de `/var/tmp/exfilgraph/` altında (OneDrive dışında) üretilir, denetlenir, sonra tek adımda `data/synthetic/<havuz>/<koşu>/` altına taşınır. Aynı komut tekrar verildiğinde biten koşular atlanır, yarım kalan koşu baştan üretilir. Yarım kalanların günlükleri aynı yerde durur.

## Havuz

`configs/havuz.json`: 10 koşu, her biri 6 saat. 6 eğitim (biri sızıntısız), 2 doğrulama, 2 test. Bölme koşu düzeyindedir; aynı koşunun pencereleri iki kümeye dağılmaz.

| Koşu dosyası | İçerik |
|---|---|
| `trafik.pcap.gz` | İçeriksiz yakalama: başlıklar, TLS el sıkışması ve yükün ilk 5 baytı |
| `etiket_*.jsonl` | Oturum başına port, protokol, kanal, etiket, süre ve gönderilen bayt |
| `akislar.parquet` | 300 sn'lik etiketli akış dilimleri; grafın doğrudan girdisi |
| `ozet.json` | Denetim sonucu, sınıf dağılımı, disk, bellek, özet değerleri (SHA-256) |
| `senaryo.json`, `yakalama.txt` | Ayarlar; yakalanan ve düşen paket |

## Her koşuda otomatik denetim

`src/exfilgraph/verify.py`; uyku ve duvar saati için `sim/uyku.py`. Biri bile bozulursa koşu havuza girmez:

- çekirdekte düşen paket 0; PCAP ve akış dilimlerindeki paket sayısı yakalayıcınınkiyle aynı
- hiçbir zaman damgası geri gitmiyor
- 60 saniyeden uzun sessizlik yok (uyku ya da donma belirtisi)
- her oturumun tam bir istemci kaydı var; kanal, zaman ve bayt uyuşuyor
- her oturumun TLS 1.3 ya da QUICv1 sürümü paketten okunmuş
- planlanan bütün etkinlikler görülmüş, sızıntılar planlanan anda başlamış
- 300 sn ve 3600 sn grafları PyG'ye dönüşüyor, etiketsiz kenar yok

`tests/test_dogrulama.py` bu kuralları bilerek bozulmuş verilerle sınar.

## Gerçekçilik sınırları

- DoH istekleri HTTP/1.1 üzerinde; gerçek istemciler HTTP/2 kullanır.
- QUIC akışında HTTP/3 çerçeveleri yok, yalnızca QUIC taşıması gerçek.
- TLS parmak izi Python/OpenSSL'e ait, tarayıcıya değil. JA3/JA4 **öznitelik yapılmamalı**.
- On iki cihaz küçük bir ağdır; kullanıcı davranışı basittir.
