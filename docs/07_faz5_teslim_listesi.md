# Faz 5 teslim kontrol listesi (28.12.2026)

**Durum:** Faz 4 kapandı, veri ve model donmuş durumda. Kaçınma ve hız ölçümleri yapıldı, ikisinin de hedefi tutmadı ([`faz5_raporu.md`](../reports/faz5_raporu.md)). Teslim paketi hazır ve onayla GitHub'a yüklendi.

**Kurallar:** yeni PCAP üretilmez, `v2_test_01-24` kapalı kalır, donmuş model ve eşik (0,818) değişmez. Commit ve push 28.12.2026'da onaylandı.

## 1. Hazır olanlar

- [x] **Kilit:** 873 / 873 dosya aynı (`scripts/faz4_kilit.py --dogrula`).
- [x] **P7:** `p7_ozetler.json` içindeki 411 dosya (sonuç, skor ve veri) aynı; `reports/faz4/p7/` içinde fazladan dosya yok.
- [x] **Donmuş model:** `p6_ozetler.json` içindeki 4 model, 10 girdi ve 11 kod dosyası aynı.
- [x] **Testler:** 177 geçti, 3 atlandı, hata yok (`scripts/test_paralel.sh`). Atlananlar, Faz 3 raporu doldurulduğu için geçersiz kalan şablon testleridir.
- [x] **Yedek:** son hal `%USERPROFILE%\ExfilGraph_yedek_20261228_son`, Faz 5 ölçümlerinden önceki hal `%USERPROFILE%\ExfilGraph_yedek_20261228`. İkisi de projeyle aynı disktedir.
- [x] **Belgeler:** README ve Faz 4 raporu aynı P7 sonucunu, görülmüş veri uyarısını ve eşik sınırlarını yazıyor.

`p7_ozetler.json` dosyasını koruyan başka bir kayıt yoktur. SHA-256 özeti: `e3616c0af22fdfecca081054d635c1724841080db545dc04177a8fb6bafe854e`

## 2. Yol haritası ölçütlerinin durumu

| Ölçüt | Durum |
|---|---|
| Recall ≥ %95 | **Tutmadı:** P7'de olay 63 / 72 (%87,5), kenar 0,709 |
| PR-AUC ≥ %92 | **Tutmadı:** P7'de AP 0,911 |
| FPR < %1; projenin sıkı hedefi ≤ %0,05 | %1 sağlandı. %0,05 için nokta tahmini hedefte (%0,046), kanıtlanmadı |
| GNN, taban modellerden %5-10 yüksek F1 | **Tutmadı:** GNN taban modeli geçmedi |
| Dolgu/titreşim altında < %5 kayıp | **Tutmadı** (yaklaşık test, kesin kanıt değil): yanıt dolgusunda olay kaybı %52-57, 120-300 sn titreşimde %13-14. Giden dolgu ve 30 sn titreşimde < %5 |
| Çıkarım < 50 ms / pencere | **Tutmadı:** 1 saatlik tabloda çıkarım 85 ms (95. yüzdelik 185 ms); özellik hesabı dahil ~25 sn |
| Açıklanabilirlik | Fidelity ölçütü sağlandı. GNNExplainer yerine TreeSHAP kullanıldı, çünkü seçilen model GNN değil |

## 3. Verilen kararlar (28.12.2026)

1. **Kaçınma testi:** yapıldı; kayıtlı akış tablolarında yaklaşık duyarlılık testi, kesin kanıt değildir.
2. **Hız ölçümü:** yapıldı; `reports/faz5/hiz.json`.
3. **Docker/FastAPI paketleme: kapsam dışı.** Projede Dockerfile ya da servis kodu yoktur.

## 4. Teslim adımları

- [x] Ölçümler yapıldı ve yazıldı: [`faz5_raporu.md`](../reports/faz5_raporu.md).
- [x] Final raporu: [`final_raporu.md`](../reports/final_raporu.md).
- [x] Temiz ortamda kurulum: başarılı, [`temiz_kurulum.md`](../reports/faz5/temiz_kurulum.md).
- [x] Lisans: MIT (`LICENSE`).
- [x] Kapsam: `data/` ve makale PDF'i teslim dışı, [`08_veri_ve_kapsam.md`](08_veri_ve_kapsam.md).
- [x] Son denetim ve son yedek (bölüm 1).
- [ ] Yedeğin ayrı bir diske kopyalanması (öneri).
- [x] Genel rapor: [`ExfilGraph_Genel_Rapor.pdf`](../reports/ExfilGraph_Genel_Rapor.pdf); kaynak `reports/genel_rapor.md`, derleme `scripts/genel_rapor.py`.
- [x] Commit ve push: [Doki54TR/ExfilGraph](https://github.com/Doki54TR/ExfilGraph), gizli bilgi taramasından sonra herkese açık.
- [x] WSL'deki temiz kurulum klasörü silindi.
