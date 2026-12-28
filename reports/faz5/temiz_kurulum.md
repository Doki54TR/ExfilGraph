# Temiz kurulum denemesi (28.12.2026)

**Sonuç: başarılı.** Teslim kopyası (`data/` ve makale PDF'i olmadan, ~25 MB) boş bir ev klasöründe, paket önbelleği ve eski ortam kullanılmadan kuruldu.

| Adım | Sonuç |
|---|---|
| Sistem | WSL2 Ubuntu 24.04, Python 3.12.3 |
| `bash scripts/ortam_kur.sh` | Hatasız, 5 dk 37 sn; 118 paket, 2,1 GB. `pip check` temiz |
| Sürümler | PyTorch 2.15.0 (CPU), PyTorch Geometric 2.8.1 |
| `bash scripts/test_paralel.sh`, ilk deneme | 174 geçti, 4 atlandı, **1 hata** |
| Düzeltmeden sonra | **175 geçti, 5 atlandı, hata yok** |
| Donmuş modelin yüklenmesi | Başarılı; eşik 0,81778 |

- **Bulunan hata:** `test_closed_phase3_results_cannot_be_overwritten` testinin `--gelistirme` durumu veri havuzunun diskte olmasını bekliyordu. Havuz yoksa artık gerekçesiyle atlanıyor. Model ve özellik kodu değişmedi.
- **Atlanan 5 test:** 3'ü doldurulmuş Faz 3 raporunun eski şablon testleri, 2'si teslimde bulunmayan veriyi isteyen testlerdir.
- **Sınır:** aynı bilgisayarda, yeni bir sanal ortamda denendi; başka bir makinede ya da Windows'ta denenmedi. `python3-venv` önceden kuruluydu. Simülasyon çalıştırılmadı.
- **Temizlik:** deneme klasörü (`~/exfilgraph_temiz_20261228`, 2,8 GB) 28.12.2026'da silindi; asıl ortam `~/exfilgraph/.venv` duruyor.
