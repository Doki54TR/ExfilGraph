# Etiket normalizasyonu

Makine okunur eşleme: `configs/etiket_esleme.yaml`. Biçim denetimi: `configs/etiket_esleme.schema.json`. Uygulayan kod: `src/exfilgraph/labels.py`.

## Sınıflar

Makalenin beş amacı: `RECON`, `INTRUSION`, `C2`, `EXFIL`, `DOS`. Bunlara üç yardımcı sınıf ekledik:

| Sınıf | Neden gerekli |
|---|---|
| `BENIGN` | Makale saldırı amaçlarını sınıflar; zararsız trafik bunlardan biri değildir |
| `GENERIC_MALICIOUS` | Amaç makul biçimde belirlenemiyorsa kullanılır (makale 4.2.4) |
| `UNLABELED` | Doğrulanmamış arka plan; zararsız **sayılmaz** |

Makaledeki "Non-Attack-Oriented" çalışmaları sınıflar, akışları değil. `BENIGN` yerine kullanılmamalı.

## Her etiketin üç çıktısı

- `seviye1`: bir ya da daha çok amaç. Makale 4.2.4 çoklu eşlemeye izin verir.
- `guven`: yüksek, orta, düşük.
- `hedef`: ana ikili görev için 1 (sızıntı), 0 (sızıntı değil), `null` (kullanma).

`hedef = 0` "zararsız" demek **değildir**. C2 ve DoS akışları da 0'dır; bunlar zor negatiftir.

## Kurallar

1. Amaç esas alınır, ham etiketin adı değil (4.2.2).
2. `hedef = 1` yalnızca tek amacı `EXFIL` olan etiketlere verilir.
3. Amaç belirsizse `hedef = null`. Belirsiz örnek ne pozitif ne negatif sayılır.
4. Bilinmeyen etiket hata verir, sessizce `BENIGN` olmaz.
5. Bir kenarda sızıntı dilimi varsa kenar 1'dir. Sızıntı yok ama etiketi bilinmeyen dilim varsa kenar `null` olur.

## Tartışmalı kararlar

| Ham etiket | Karar | Gerekçe |
|---|---|---|
| DoHBrw `Malicious` | `C2+EXFIL`, `null` | dns2tcp, DNSCat2 ve Iodine genel tünel araçları. Makale P18'de sızıntıyı yalnızca "potential misuse" diye anıyor |
| CICIDS2017 `Infiltration` | `INTRUSION`, 0 | Dropbox'tan indirme ve port taraması |
| Bot-IoT `Keylogging` | `EXFIL+INTRUSION`, `null` | Tuş kaydı toplama ve indirme aynı etikette karışık |
| CTU-13 `From-Botnet-*ICMP` | `DOS`, 0 | Senaryo 11 belgesi ICMP DoS diyor |
| CTU-13 `To-Botnet-*` | `UNLABELED`, `null` | Veri sahibinin açık uyarısı |
| UNSW `Generic` | `GENERIC_MALICIOUS`, `null` | Amaç çıkarılamıyor |
| UNSW `Worms`, `Fuzzers`, `Analysis` | Düşük güven, 0 | Amaç bulanık, ama sızıntı olmadıkları açık |

## Doğrulama durumu

| Veri seti | Durum | Sonuç |
|---|---|---|
| CTU-13 Senaryo 11 | Gerçek dosyada denendi | 58 farklı etiketin tamamı eşlendi. 96.377 `UNLABELED`, 8.143 `DOS`, 2.710 `BENIGN`, 21 `C2` |
| UFU-DoH-EXF | Gerçek dosyada denendi | 1.016.438 `BENIGN`, 32.137 `EXFIL`; makaleyle aynı |
| Simülasyon | Her koşuda otomatik denetlenir | Her oturum tek istemci kaydına bağlanır; eksik ya da fazla oturum hata verir |
| Bot-IoT, DoHBrw, CICIDS2017, UNSW-NB15 | **Dosyada denenmedi** | Eğitim kapsamı dışında. Kurallar belgelerden ve bilinen etiket adlarından yazıldı. Yazım farkı çıkarsa kod hata verir |
| CTU-13'ün diğer 12 senaryosu | **Denenmedi** | ICMP kuralı yalnızca Senaryo 11 belgesine dayanıyor |
