# Faz 3 beklenen çıktı şeması

**Durum: BEKLİYOR.** Bu belge, 34 koşuluk `v2` havuzu tamamlandığında oluşacak dosyaları tanımlar. Şu an tamamlanan koşu 0/34'tür; aşağıdaki `havuz_v2_2s` klasörleri henüz yoktur.

`<havuz>`: `configs/havuz_v2_2s.json` için `havuz_v2_2s`. 6 saatlik eski liste (`havuz_v2`) kullanılırsa yapı aynıdır, yalnızca klasör adı değişir.

## 1. Dosya ağacı

```text
data/synthetic/<havuz>/                       34 koşu klasörü, koşu başına 17 dosya, toplam 578
  v2_train_01 ... v2_train_06                 v2_train_06 sızıntısız
  v2_val_01   ... v2_val_04
  v2_test_01  ... v2_test_24
    senaryo.json
    trafik.pcap.gz
    yakalama.txt
    etiket_h1.jsonl ... etiket_h12.jsonl
    akislar.parquet
    ozet.json
data/processed/faz2/                          ortak önbellek; koşu başına 6, toplam 204 yeni tablo
  <koşu>_<pair|session>_<pencere>_<geçmiş>_<özet>.parquet
reports/faz3/<havuz>/                         eğitim çıktısı, 7 dosya
  sonuclar.json
  skorlar_pair.parquet      skorlar_session.parquet
  aciklama_xgb_pair.csv     aciklama_xgb_session.csv
  aciklama_gnn_pair.csv     aciklama_gnn_session.csv
reports/faz3/sonuclar_beklenen_ornek.json     iskelet (hazır, değer içermez)
reports/faz3_raporu.md                        şablon (hazır, metrikler bekliyor)
```

Üretim sürerken geçici olarak görülebilenler: `/var/tmp/exfilgraph/<havuz>/<koşu>-<tarih>/` (WSL) ve `data/synthetic/<havuz>/<koşu>.kismi/`. İkisi de tamamlanmış koşu sayılmaz.

## 2. Koşu dosyaları

| Dosya | Amaç | Doğrulama kuralı |
|---|---|---|
| `senaryo.json` | Tohumdan üretilen plan | SHA-256 değeri `ozet.json` içindeki `senaryo_sha256` ile aynı; liste sonradan değişirse üretici hata verir |
| `trafik.pcap.gz` | İçeriksiz paket yakalaması | Boyutu `pcap_gz_bayt` ile aynı; SHA-256 değeri kopyalama sırasında denetlenir |
| `yakalama.txt` | Yakalanan ve çekirdeğin düşürdüğü paket sayısı | `cekirdek_dusen=0`; yakalanan sayı PCAP'teki paket sayısına eşit |
| `etiket_h1..h12.jsonl` | Cihaz başına gerçek bağlantı kayıtları | Akışlarla eşleşir; plandaki bütün etkinlikler görülür. Ortak DoH kayıtlarında `sorgular` alanı vardır |
| `akislar.parquet` | Etiketli akış dilimleri | Paket sayısı korunur; şifreleme yalnızca TLS1.3 ya da QUICv1. `sizinti_sorgu` ve `zararsiz_sorgu` etikettir, öznitelik yapılamaz |
| `ozet.json` | Denetim sonucu; koşunun `TAMAM` kanıtı | Bütün denetimlerden sonra yazılır. `v2`'de `uyku_denetimi` alanı zorunludur |

### Bir koşunun `TAMAM` sayılması için

1. Düşen paket 0, geri giden zaman damgası 0, en uzun sessizlik 60 sn'den kısa.
2. Her sızıntı planlanan andan en çok 30 sn sapmayla başlar.
3. Koşu sırasında Kernel-Power 42, 107, 506 ya da 507 kaydı yoktur.
4. Duvar saati sapması ve plandan süre farkı en çok 15 sn'dir.
5. Bütün graf kenarları etiketlidir ve PyG dönüşümü geçerlidir.

Biri bile tutmazsa koşu havuza girmez. **`ozet.json` elle yazılmaz, yarım koşudan üretilmez.**

### `ozet.json` alanları

| Grup | Alanlar |
|---|---|
| Kimlik | `kosu`, `tohum`, `bolme`, `senaryo_surumu`, `senaryo_sha256` |
| Yakalama | `paket`, `dusen`, `kapsam_disi_paket`, `geri_giden_damga`, `sure_s`, `en_uzun_sessizlik_s`, `pcap_bayt`, `pcap_gz_bayt`, `pcap_gz_sha256` |
| İçerik | `cihaz`, `oturum`, `akis_dilimi`, `port_yeniden_kullanimi`, `etiketler`, `seyrelen_doh_kenari`, `doh_seyrelme`, `graflar` |
| Uyku denetimi | `uyku_denetimi`: `surum`, `windows_baslangic`, `windows_bitis`, `duvar_saati_sapmasi_s`, `uyku_kaydi`, `sure_sapmasi_s` |
| Kaynak kullanımı | `laboratuvar_s`, `denetim_s`, `denetim_bellek_mib`, `en_cok_bellek_artisi_mib`, `en_az_bos_bellek_mib`, `bos_bellek_5dk_mib` |

## 3. Eğitim çıktıları

| Dosya | Amaç | Doğrulama kuralı |
|---|---|---|
| `sonuclar.json` | Bütün modellerin ölçümleri | Alanları iskeletle aynı; `test` için model başına 72, `val` için 12 olay |
| `skorlar_*.parquet` | `val` ve `test` kenar skorları | Yalnızca `val` ve `test` satırları; 4 ana modelin sütunu |
| `aciklama_xgb_*.csv` | Bütün `test` alarmlarının TreeSHAP gerekçesi | Satır sayısı XGBoost'un `test` alarm sayısına (`tp` + `fp`) eşit; alarm yoksa dosya oluşmaz |
| `aciklama_gnn_*.csv` | Koşu başına en çok 12 GNN alarmının gerekçesi | `artik` sütunu büyük satırların gerekçesi güvenilir değildir |

### `sonuclar.json` üst alanları

| Alan | İçerik |
|---|---|
| `uyari` | Gerçek çalıştırmada `null`; iskelette `BEKLİYOR` |
| `bolme` | `train`, `val`, `test` koşu adları |
| `secilen_model_val` | Yalnızca `val` ile seçilen model |
| `secim` | Düzey başına seçilen ve elenen öznitelikler |
| `sonuclar` | 20 model/düzey; her birinde `esik`, `val`, `test`, `bilgi`. `session` satırlarında ayrıca çift birimi ölçümleri, sinir ağlarında `tohumlar` |
| `esik_taramasi_val` | 8 ana model için 7 FPR bütçesi |
| `sure`, `aciklama` | Süre ölçümleri; özellik önemleri |

## 4. İskelet ve doğrulayıcı

`reports/faz3/sonuclar_beklenen_ornek.json`, Faz 2'nin gerçek `sonuclar.json` dosyasının biçiminden türetildi. Ölçüm alanları `null`, metin alanları `BEKLİYOR`dur. İçindeki koşu ve olay adları plandan gelir, ölçüm değildir.

```bash
python scripts/faz3_dogrula_semalar.py                                                  # şablon + iskelet
python scripts/faz3_dogrula_semalar.py --sonuc reports/faz3/havuz_v2_2s/sonuclar.json   # gerçek sonuç
```

Doğrulayıcı şunları reddeder:

- iskelette herhangi bir sayı, eksik ya da fazla alan, plandan farklı olay listesi
- bekleyen raporda doldurulmuş ölçüm hücresi, eksik bölüm ya da model satırı
- gerçek `sonuclar.json` yokken "tamam" gösterilen rapor

**Sınırı:** yalnızca biçimi denetler. Bir sayının doğru ölçüldüğünü kanıtlamaz; bunun kanıtı `ozet.json` dosyaları ve skor tablolarıdır.

## 5. 2 saatlik koşuya özgü notlar

- 3600 sn'lik pencere modelleri koşu başına yalnızca 2-3 pencere görür; sonuçları zayıf kanıt sayılmalıdır.
- 12 pencerelik uzun geçmiş (1 saat) koşunun ancak ikinci yarısında tam dolar.
- Sonuçlar 6 saatlik `v1` sonuçlarıyla doğrudan karşılaştırılamaz.
