# Graf veri modeli ve özellik sözlüğü

Kod: `src/exfilgraph/flows.py` (PCAP'ten akış dilimine), `src/exfilgraph/graph.py` (dilimden grafa). Bu belgedeki adlar koddakilerle aynıdır; `tests/test_docs.py` bunu denetler.

## Boru hattı

1. **PCAP → akış dilimi.** Her bağlantı (5'li: iki IP, iki port, protokol) taban pencere sınırlarında bölünür. Üç saat açık kalan bir oturum 36 ayrı dilim olur. Bölmeseydik yavaş sızıntı tek satıra sıkışır, zamansal modelin göreceği bir dizi kalmazdı.

   Her dilim `session` kimliğini taşır: `cihaz:port>hedef:port/protokol#sıra`. Sıra numarası, aynı portu yeniden kullanan ikinci bağlantıyı ayırır (TCP'de yeni SYN, QUIC'te yeni Initial). `src_port`, `proto`, `channel` ve `label_raw` da dilimde kalır.
2. **Dilim → graf.** Her pencere için bir yönlü graf kurulur. Pencereler 5 dakika (taban) ve 1 saattir (aynı dilimlerden toplanır); şu an örtüşmezler.
3. **Graf → PyG.** `to_heterodata`, `HeteroData` üretir.

## Düğümler ve kenarlar

| Öğe | Tanım | Kimlik |
|---|---|---|
| `host` düğümü | İç ağ önekindeki cihaz | IP |
| `dst` düğümü | İç ağ dışındaki hedef | IP |
| `sends_to` kenarı (`host → dst`) | Pencere içindeki tüm TCP/UDP trafiğinin özeti; çift başına bir kenar | (cihaz, hedef) |
| `rev_sends_to` kenarı | Aynı özniteliklerle ters yön; GNN'in hedeften cihaza bilgi taşıması için | aynı |

**Yön:** `up` her zaman iç → dış demektir, bağlantıyı kimin başlattığı önemli değildir. **Bayt:** IP paket uzunluğudur; başlıklar ve ACK'ler dahildir.

İç-iç trafik ve IPv6 kapsam dışıdır.

## Kenar özellikleri

Seviye 2 kısaltmaları: **H** hız/patlama, **P** paket boyutu/yön, **Z** zaman/periyodiklik, **B** bağlantı/oturum, **İ** hedef/ilişki.

| Ad | Sv.2 | Tanım | Boş olduğu durum |
|---|---|---|---|
| `n_sessions` | B | Penceredeki farklı bağlantı sayısı | - |
| `bytes_up`, `bytes_down` | P | Toplam bayt | - |
| `uplink_ratio` | P | `bytes_up / (bytes_up + bytes_down)` | trafik yok |
| `pkts_up`, `pkts_down` | P | Paket sayısı | - |
| `size_up_mean`, `size_up_std` | P | Giden paket boyutu; dilimler paket sayısıyla birleştirilir | giden paket yok |
| `size_down_mean`, `size_down_std` | P | Gelen paket boyutu | gelen paket yok |
| `iat_mean`, `iat_std` | Z | Paketler arası süre (sn); dilim değerlerinin paket ağırlıklı ortalaması | tek paketli dilimler |
| `session_dur_mean` | B | Oturumların **bu pencere içindeki** ortalama süresi | - |
| `active_span` | B | İlk paketten son pakete süre | - |
| `rate_up` | H | `bytes_up / pencere süresi` | - |
| `n_bursts` | H | Giden veri patlaması sayısı; 1 sn sessizlik yeni patlama başlatır | - |
| `periodicity` | Z | `max(0, 1 - std/ortalama)`, patlama aralıkları üzerinden. 1 sabit aralık, 0 rastgele | 4'ten az patlama |
| `is_new_edge` | İ | Cihaz bu hedefle ilk kez mi konuşuyor | - |
| `edge_age` | İ | İlk temastan bu yana pencere sayısı | - |
| `hist_bytes_up` | İ | Önceki pencerelerde bu hedefe giden toplam bayt | - |
| `hist_presence` | İ | Önceki pencerelerin kaçında temas vardı (oran) | ilk pencere |
| `ch_tls`, `ch_doh`, `ch_quic`, `ch_other` | B | Giden baytın kanallara oranı | - |

## Düğüm özellikleri

| Düğüm | Ad | Sv.2 | Tanım |
|---|---|---|---|
| host | `out_degree` | İ | Hedef çeşitliliği |
| host | `new_dst` | İ | İlk kez görülen hedef sayısı |
| host | `dst_entropy` | İ | Giden baytın hedeflere dağılım entropisi (bit) |
| host | `host_bytes_up` | H | Toplam giden bayt |
| host | `host_uplink_ratio` | P | Cihaz düzeyinde giden oran |
| host | `host_sessions` | B | Toplam oturum |
| host | `up_vs_history` | İ | `log2((giden+1) / (kendi geçmiş medyanı+1))`; ilk pencerede boş |
| dst | `in_degree` | İ | Bu hedefle konuşan iç cihaz sayısı |
| dst | `dst_bytes_up` | H | Hedefin aldığı toplam bayt |
| dst | `dst_uplink_ratio` | P | Hedef düzeyinde giden oran |
| dst | `top_host_share` | İ | Alınan baytta en büyük tek cihazın payı |
| dst | `dst_age` | İ | İlk görülmeden bu yana pencere sayısı |

## Şifreli protokollerde görünürlük

| Bilgi | TLS 1.3 | DoH | QUIC |
|---|---|---|---|
| IP, port, boyut, zaman, yön | Var | Var | Var |
| Protokol sürümü | ServerHello'da açık | TLS ile aynı | Uzun başlıkta açık |
| SNI | Açık; ECH varsa gizli | Çözümleyicinin adı | Initial paketinden türetilebilir |
| Gerçek hedef | IP (CDN paylaşımlı olabilir) | **Görünmez**, yalnızca çözümleyici | IP; bağlantı göçüyle değişebilir |

DoH, trafiğe bakılarak değil bilinen çözümleyici IP listesiyle ayrılır (`doh_servers`). Listede olmayan çözümleyici `tls` görünür.

## Veri sızıntısını (leakage) önleme kuralları

- Geçmişe dayalı özellikler yalnızca önceki pencereleri görür. `test_features_do_not_see_the_future` bunu sınar.
- IP adresi, kaynak portu, SNI ve mutlak saat **öznitelik değildir**. `data[...].ip` yalnızca takip içindir.
- Boş değerler 0 yapılır, yanına ayrı bir geçerlilik maskesi eklenir. Böylece "ölçülemedi" ile "sıfır" karışmaz.
- Eğitim/test bölmesi pencereye göre değil **koşuya göre** yapılır; bölme `configs/havuz.json` içinde sabittir.
- Ölçekleme istatistikleri yalnızca eğitim kısmından hesaplanmalıdır (Faz 2).

## Bilinen sınırlar

- DoH sızıntısı, aynı cihazın meşru DoH trafiğiyle **aynı kenarda** birleşir ve seyrelir. Bu en zor durumdur. Oturum bilgisi `akislar.parquet` içinde kayıpsız durduğu için Faz 2'de oturum ya da kanal düzeyinde kenar, veri yeniden üretilmeden kurulabilir (`tests/test_oturum.py`).
- `periodicity` titreşimle zayıflar. Destekleyici bir sinyaldir, tek başına kanıt değildir.
- Hedef kimliği IP olduğu için CDN arkasındaki farklı hizmetler tek düğümde birleşir.
- Okuyucu yalnızca klasik PCAP + Ethernet + IPv4 destekler (pcapng ve VLAN yok). ServerHello birden çok pakete bölünürse sürüm okunamaz.
