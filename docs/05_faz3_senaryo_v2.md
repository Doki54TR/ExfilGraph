# Faz 3: uyku denetimi (sürüm 2) ve senaryo v2

## Sürüm notu: çekirdek denetim 1 → 2 (22.12.2026)

**Neden:** Bilgisayar uyuyunca sanal makine saatiyle birlikte donar. PCAP'te boşluk oluşmaz, `verify.py` bunu göremez. Faz 2'de böyle bir donma (78 sn) elle bulundu.

**Ne değişti:** `sim/uyku.py` eklendi; `sim/havuz_uret.py` her koşunun sonunda çağırır. Aşağıdakilerden biri olursa koşu `TAMAM` sayılmaz ve havuza taşınmaz:

| Kural | Kaynak |
|---|---|
| Laboratuvar açıkken 42, 107, 506 ya da 507 numaralı Kernel-Power kaydı var | Windows System günlüğü |
| Yakalama saati Windows saatinden 15 sn'den fazla sapmış | Koşunun başında ve sonunda iki saat birlikte okunur |
| Yakalanan süre plandan 15 sn'den fazla farklı | PCAP'in ilk ve son paketi |
| Windows saati ya da günlüğü okunamıyor veya günlük koşunun başını kapsamıyor | Uyumadığı kanıtlanamayan koşu reddedilir |

Sonuç `ozet.json` içindeki `uyku_denetimi` alanına yazılır. v2 havuzunda bu alanı olmayan koşu tamam sayılmaz. v1 koşuları denetimden önce üretildi, aralıkları Faz 2'de elle denetlendi; onlarda alan aranmaz.

**Diğer değişiklikler:**

- Üretimin geçici dosyaları 22.12'de `data/interim/uretim/` altına alınmıştı; OneDrive yükü yüzünden 23.12'de `/var/tmp/exfilgraph` altına geri taşındı.
- `labels.py`: istemci kaydında `sorgular` varsa DoH etiketi oturum yerine **dilim** başına verilir. v1 kayıtlarında bu alan yoktur, sonuç değişmez.
- `mixing.py`: seyrelmeyi ortak oturumu da sayarak ölçer. `alt_edges.dilution` v2'de oturum düzeyinde hep 0 verir, **v2 için kullanılmamalı**. O dosya değiştirilmedi, çünkü değişirse Faz 2 önbelleği geçersiz olur.
- `scripts/test_paralel.sh`: bütün testleri dört parçada aynı anda çalıştırır.

**v1'e etkisi yok:** 10 koşunun senaryo SHA-256 değerleri ve seyrelme sayıları aynı. `pilot_01` ve `duman_01` yeni kodla baştan denetlendi; özetleri ve akışları aynı çıktı.

## Senaryo v2

Kod: `sim/senaryo_v2.py`. v1 senaryosunu alır, üç zorluk ekler. v1 üreticisi değişmedi. Liste dosyasındaki `"senaryo": "v2"` alanı sürümü seçer.

### 1. Ortak DoH bağlantısı

Her cihazın çözümleyicisine tek bir açık bağlantısı vardır. Meşru sorgular da tünel sorguları da oradan geçer. Bağlantı 160-300 sn boşta kalınca ya da 10-40 dakikalık ömrü dolunca kapanır, sonraki sorguda yeniden açılır. Bu davranış **bütün** cihazlarda vardır.

**Düzeltme (22.12.2026):** Sınır ilk pilotta 60-180 sn idi. Meşru sorguların arası 150 sn'ye çıkabildiği için meşru bağlantılar sık kapanıyor, tünel ise bağlantıyı açık tutuyordu; oturumun yaşı sızıntıyı ele veriyordu (AUC 0,77). 160-300 sn ile meşru bağlantılar da ömrünü doldurur (AUC 0,50). İlk pilotun verisi `pilot_v2`, yenisi `pilot_v2b` altındadır.

Bir dilimde en az bir tünel sorgusu varsa etiketi `exfil_doh`, yoksa `benign_doh` olur. Dilim özeti sorgu sayılarını da taşır: `sizinti_sorgu`, `zararsiz_sorgu`. **Bu sütunlar etikettir, öznitelik yapılamaz.**

### 2. Zor negatifler

| Etiket | v1 | v2 | Davranış |
|---|---|---|---|
| `benign_kisisel_senkron` | 2 | 6 | Tek cihaz, tek hedef. Yeni eklenen 4'ünün oturumu 20-80 gönderimlik |
| `benign_cihaz_bulutu` | 0 | 4 | Tek kesintisiz oturum, 0,3-2,5 KB gönderim: TLS/QUIC sızıntısına en yakın biçim |

Hepsinin hedefi yalnızca kendisine aittir ve sızıntıyla aynı başlangıç/süre dağılımını kullanır.

### 3. Düzensiz sızıntı

Gönderim aralıkları log-normaldir (sigma 0,8-1,3; en çok ortalamanın 5 katı).

| | v1 | v2 |
|---|---|---|
| Ortalama aralık, TLS/QUIC | 30-120 sn | 15-120 sn |
| Ortalama aralık, DoH | 15-45 sn | 15-60 sn |
| Aralığın değişim katsayısı (kuramsal) | 0,12-0,46 | 0,87-1,30 |

Zor negatiflerin yaklaşık yarısı da aynı dağılımı kullanır; düzensizlik de sızıntı belirtisi değildir.

## Havuz

`configs/havuz_v2.json`: 34 koşu, her biri 6 saat, bütün tohumlar yeni.

| Bölme | Koşu | Tohum | Sızıntı olayı |
|---|---|---|---|
| train | 6 (biri sızıntısız) | 1101-1106 | 15 |
| val | 4 | 1201-1204 | 12 |
| test | 24 | 1301-1324 | 72 |

`val` 2'den 4'e çıktı: Faz 2'de iki koşuyla yapılan seçim gürültülüydü. `test` 24 koşudur, çünkü iki yanlı %95 aralıkla ≥ %95 recall ancak 72/72 yakalamayla kanıtlanabilir.

`configs/duman_v2.json` yaklaşık 2 dakikalık deneme, `configs/pilot_v2.json` 1 saatlik pilottur. Pilot ölçümleri: `scripts/faz3_pilot.py`.

## Sınırlar

- Ortak bağlantı HTTP/1.1'dir; sorgular sıraya girer. Gerçek HTTP/2'de iç içe geçerler.
- Zor negatifler sızıntıyla bilerek örtüşür. Faz 2'nin %0,05 FPR hedefi v2'de tutmayabilir; bu bir hata değil, ölçülmek istenen sınırdır.
- v2'nin aralıkları da bizim seçimimizdir; gerçek ağ için kanıt değildir.
