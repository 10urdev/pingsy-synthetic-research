# Pingsy — Sentetik Pazar Araştırması (Silicon Sampling) Case Study

> **0 TL maliyetle, yanlılık kontrollü sentetik kullanıcı örneklemi kullanarak Pingsy'nin Türkiye pazarındaki değer önerilerini (A/B/C), güven açıklarını ve kullanıcı itirazlarını ön-test etme; ardından ham çıktıları insan denetimiyle (Human-in-the-Loop Audit) doğrulayarak somut ürün ve büyüme kararlarına dönüştürme çalışması.**

---

## 1. Proje Amacı

**Pingsy**, kalabalık ağlarda (KYK/özel yurt, ortak Wi-Fi, akşam yoğunluğundaki VDSL/Fiber ve 4G/5G hotspot) klasik hız testlerinin gizlediği **anlık ping sıçramalarını (P95 spike), jitter'ı, paket kaybını ve ağ stabilitesini** ölçen web/mobil teşhis aracıdır.

Gerçek reklam bütçesi harcamadan veya açılış sayfası metinlerini varsayımla seçmeden önce, Türkiye gerçekliğine uygun **30 katmanlı sentetik persona** üzerinde 3 farklı değer önerisi başlığını (A/B/C) ve **"Hiçbiri (NONE)"** seçeneğini test eden, tekrarlanabilir ve denetlenebilir bir **Silicon Sampling** deney hattı kuruldu.

---

## 2. Hipotez ve Test Edilen Değer Önerileri

| Varyant | Konumlandırma Ekseni | Test Edilen Başlık |
| :---: | :--- | :--- |
| **A** | Oyun / Ping Spike | *"Oyun ortasında pingin neden fırlıyor? 10 saniyede jitter ve paket kaybını yakala."* |
| **B** | İSS / Kanıt | *"Hız testine kanma: Gerçek internet stabiliteni ölç, kopma ve dalgalanmayı kanıtla."* |
| **C** | Mobil / Kalabalık Ağ | *"Kalabalık alanlarda 4G/5G ve Wi-Fi kararlılığını tek tıkla test et."* |
| **NONE** | Tıklamama (Red) | Hiçbir başlık kullanıcıyı tıklamaya ikna etmedi. |

**Ana Hipotez:**
- Yurt ve ev oyuncuları **A (Oyun / Ping Spike)** veya İSS şikayeti odağında **B (İSS / Kanıt)** başlıklarına yönelirken; dışarıdan çalışanlar **C (Mobil / Kalabalık Ağ)** başlığını tercih edecektir.
- Gerçekçi bir red oranını yakalamak için örnekleme eklenen **anti-personalar** ağırlıklı olarak `NONE` seçecek ve düşük `click_intent` (1–2) verecektir.

---

## 3. Metodoloji ve Yanlılık (Bias) Kontrolleri

LLM tabanlı sentetik araştırmalardaki en yaygın 3 metodolojik hataya karşı kod seviyesinde önlem alındı:

1. **Katmanlı Örneklem + Anti-Persona Kontrol Grubu (`personas.csv`, N=30):**
   - `yurt_oyuncu` (10 kişi): KYK/özel yurt ve öğrenci evi ortak Wi-Fi oyuncuları
   - `ev_oyuncu` (8 kişi): VDSL/Fiber hattında akşam ping/jitter şikayeti yaşayan oyuncular
   - `mobil_calisan` (6 kişi): Kafe/kampüs/AVM/seyahat ortamında 4G/5G hotspot kullanan çalışanlar
   - `anti_persona` (6 kişi): *"Speedtest yetiyor"*, *"tarayıcı testine güvenmem"*, *"üşenirim"*, *"veri gizliliği şüphesi"*, *"oyun içi sayaç yetiyor"* profilleri

2. **Sıra Yanlılığı (Position Bias) Kontrolü:**
   - Her API çağrısında A, B, C seçeneklerinin sırası `random.shuffle()` ile karıştırılır ve modele harf yerine tarafsız **`Seçenek 1 / 2 / 3`** olarak sunulur.
   - Modelin yanıtı deterministik olarak orijinal varyant koduna (`A`, `B`, `C`, `NONE`) geri eşlenir ve denetlenebilirlik için `presented_order` ile `selected_position` alanları `results.jsonl` dosyasına kaydedilir.

3. **Aşırı Onaylama (Sycophancy) Kırıcı Sistem Prompt'u & Structured Outputs:**
   - Sistem prompt'u modele zamanının kısıtlı olduğunu, kibar olmaması gerektiğini ve gerçekten tıklamayacaksa **1–2 puan** vermesini açıkça emreder.
   - Her katılımcının en az bir somut şüphe/kullanmama sebebi (`main_objection`) üretmesi **Pydantic Structured Outputs (JSON)** şemasıyla zorunlu tutulur.
   - Doğal cevap çeşitliliği için `temperature = 0.75` kullanılır.

---

## 4. Dosya Yapısı

```text
pingsy-synthetic-research/
├── personas.csv                 # 30 katmanlı Türkiye personası
├── run_survey.py                # Yanlılık kontrollü anket motoru (shuffle + retry + resume + --limit)
├── results.jsonl                # Satır satır kaydedilen ham yapılandırılmış yanıtlar (30/30)
├── results_tablo.csv            # Ham yanıtların Excel/Sheets uyumlu UTF-8-SIG tablosu
├── analyze.py                   # İstatistikler, 300 DPI grafikler ve Gemini ile 5 itiraz teması
├── summary_report.md            # Nicel özet + LLM tarafından kümelenen 5 ana itiraz teması
├── summary_report_tablo.csv     # Özet raporun Excel/Sheets uyumlu UTF-8-SIG tablosu
├── charts/
│   ├── variant_preference.png   # Genel varyant tercih dağılımı
│   └── segment_breakdown.png    # Segmentlere göre varyant kırılımı
├── requirements.txt             # Python bağımlılıkları (resmi google-genai SDK)
├── .env.example                 # API anahtarsız ortam değişkeni şablonu
└── .gitignore                   # .env, .venv ve Python önbelleklerini dışarıda bırakır
```

---

## 5. Kurulum ve Çalıştırma

```bash
# 1. Sanal ortam oluştur ve bağımlılıkları kur (Python 3.10+)
python -m venv .venv      # Windows'ta gerekirse `py -m venv .venv`
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Ortam değişkenlerini ayarla
cp .env.example .env
# .env içine kendi GEMINI_API_KEY ve GEMINI_MODEL değerini gir

# 3. Pilot test (ilk 3 persona ile hızlı doğrulama)
python run_survey.py --limit 3

# 4. Tam anketi çalıştır (results.jsonl'daki tamamlanmış kayıtları otomatik atlar - resume)
python run_survey.py

# 5. Analiz, grafikler ve 5 ana itiraz raporunu üret
python analyze.py
```

---

## 6. Nicel Bulgular ve Görselleştirmeler

> **Deney Koşusu Notu:** Tam 30/30 örneklemde model karışımına (confounding) yol açmamak adına tüm çağrılar (`30` anket + `1` tematik kümeleme) tek model bütünlüğünde **`gemini-3.5-flash-lite`** (`temperature = 0.75`) üzerinde çalıştırılmıştır. _(`gemini-3.6-flash` ücretsiz katmanda 20 istek/gün sınırına sahiptir; `.env` üzerinden tek satırda değiştirilebilir.)_

### Öne Çıkan Nicel Sonuçlar (`N = 30`)

| Varyant | Tercih | Oran (%) | Tıklama Niyeti (1–5) | Güven Skoru (1–5) | Niyet − Güven Makası |
| :--- | ---: | ---: | :---: | :---: | :---: |
| **A: Oyun / Ping Spike** | 14 | **%46.7** | `4.00 ± 0.39` | `3.07 ± 0.47` | `+0.93` |
| **B: İSS / Kanıt** | 5 | **%16.7** | `3.80 ± 0.45` | `2.60 ± 0.55` | **`+1.20`** |
| **C: Mobil / Kalabalık Ağ** | 4 | **%13.3** | `4.00 ± 0.00` | **`3.50 ± 0.58`** | `+0.50` |
| **NONE: Hiçbiri / Tıklamam** | 7 | **%23.3** | `1.00 ± 0.00` | `1.29 ± 0.49` | `-0.29` |
| **GENEL** | **30** | **%100** | **`3.27 ± 1.31`** | **`2.63 ± 0.93`** | `+0.64` |

### Genel Değer Önerisi Tercihi
![Pingsy Değer Önerisi Tercih Dağılımı](charts/variant_preference.png)

### Segment Bazlı Kırılım
![Segmentlere Göre Değer Önerisi Tercihi](charts/segment_breakdown.png)

*(Ham tematik kümeleme çıktısı [summary_report.md](summary_report.md) dosyasında, bu çıktının ham veriyle çapraz denetimi ise aşağıdaki 7. bölümde yer almaktadır.)*

---

## 7. Analitik Değerlendirme, Ham Veri Denetimi (Audit) ve Stratejik Karar Raporu

Sentetik araştırma çıktıları körlemesine kabul edilmemiş; tüm nicel tablolar ve LLM'in ürettiği [summary_report.md](summary_report.md) özeti, satır satır ham [results.jsonl](results.jsonl) kayıtlarıyla çapraz kontrol edilerek aşağıdaki **5 boyutlu denetim raporu** çıkarılmıştır.

### 7.1 Genel Kazanan, Örneklem Ağırlığı ve Kanal Ayrımı
- **Neden A Lider Çıktı?** Varyant **A (%46,7)** genel lider oldu; bunun temel nedeni örneklemdeki 30 katılımcının 18'inin (**%60**) oyuncu olması (`yurt_oyuncu: 10`, `ev_oyuncu: 8`) ve Pingsy'nin çekirdek hedef kitlesinin gerçekten de rekabetçi oyuncular olmasıdır (`yurt_oyuncu` içinde **%80**, `ev_oyuncu` içinde **%75** tercih).
- **Tek Mesaj Tuzağı (Kritik Karar):** Buna karşın **A'yı tüm pazarlama kanallarında tek mesaj olarak kullanmak hatalıdır.** `mobil_calisan` segmentinde A'yı seçen katılımcı sayısı **0 (%0)**; bu grup **%67 C** ve **%33 B** seçmiştir. Dolayısıyla A yalnızca oyun/Discord/yurt kanallarında ana mesaj olmalı, mobil çalışan kanallarında C mesajı kullanılmalıdır.

### 7.2 Tıklama Niyeti – Güven Makası Analizi (`1,20` Puan)
- **En Yüksek Makas B'de:** En geniş niyet–güven makası **B (İSS / Kanıt)** varyantında **1,20 puan** olarak ölçüldü (`3,80` tıklama niyeti − `2,60` güven skoru).
- **Gerçek Kök Neden:** Ham yanıtlar incelendiğinde (`P07, P11, P14, P22, P23`), bu makasın temel nedeni teknik bilgiye boğulma değil; **"İSS'ye kanıtla" vaadinin yüksek olup kurumsal inandırıcılık kanıtının eksik kalmasıdır**. Bu segmentteki kullanıcılar *"Yurt yönetimi veya Türk Telekom yeni bir sitenin çıktısını ciddiye alır mı, yoksa bu süslü bir Speedtest klonu mu?"* şüphesini taşımaktadır. Teknik terim yorgunluğu (*"jitter/paket kaybı anlamıyorum"*) itirazı ise ağırlıklı olarak `NONE` seçen `P10` ve `P29` profillerinde ortaya çıkmıştır.

### 7.3 Veri Sağlığı, Standart Sapma ve Sıra Yanlılığı (Position Bias) Denetimi
- **Zayıf Nokta (Yapay Düşük Varyans):** Gerçek kullanıcı verisi yerine sentetik persona kalıplarıyla çalışıldığı için grup içi standart sapmalar yapay biçimde dar kalmıştır (`click_intent` std: **C = 0,00**, **A = 0,39**, **B = 0,45**). Bu durum sentetik örneklemin nicel dağılımı yumuşattığını gösterir.
- **Güçlü Çalışan Kontrol (Anti-Sycophancy):** `anti_persona` kontrol grubunun **6/6 (%100)** oranında `NONE` seçip `1,00/5` tıklama niyeti vermesi ve oyuncu grubundaki `P10`'un da `NONE` seçmesi, aşırı onaylama (sycophancy) kırıcı sistem prompt'unun etkin çalıştığını doğrulamaktadır.
- **Sürpriz Pozisyon Bulgusu (`selected_position`):** `NONE` dışındaki 23 seçimin pozisyon dağılımı gözle bakıldığında doğal görünse de tek tek sayıldığında dengesiz bir yığılma ortaya çıkmıştır:
  - **1. sıra:** `5` kez (`%21,7`)
  - **2. sıra:** `5` kez (`%21,7`)
  - **3. sıra:** `13` kez (**`%56,5`**)
  - Ham `presented_order` kontrolü, 18 oyuncu arasında A'nın rastgele karıştırmayla `8` kez 3. sıraya denk geldiğini ve A'yı seçen 14 kişinin `8`'inde A'nın 3. sırada olduğunu göstermektedir. Bu durum küçük örneklemdeki rastgele dağılım şansı ile olası son seçenek eğiliminin (*recency bias*) iç içe geçmiş olabileceğine işaret eder; bir sonraki iterasyonda **dengeli permütasyon (Latin square / counterbalanced design)** ve canlı A/B kalibrasyonu uygulanacaktır.

### 7.4 Ham Veri Çapraz Kontrolü (Yakalanan 3 LLM Hatası)
LLM özet raporunun ([summary_report.md](summary_report.md)) ham [results.jsonl](results.jsonl) kayıtlarıyla karşılaştırılması sonucunda **3 somut yapay zeka hatası** tespit edilmiştir:

1. **LLM Kümeleme Halüsinasyonu (5. Tema):** Özetleyici model *"İSS veya Kurum Nezdinde Geçersizlik"* temasına `P07, P14, P19, P27` personalarını atamıştır. Ancak ham veride `P19` *"kafede Wi-Fi ile hotspot arasında anlık karar verme"* sorununu, `P27` ise *"modemi kapatıp açıyorum, uğraşmam"* alışkanlığını dile getirmektedir — ikisinin de İSS/resmi raporla ilgisi yoktur. Buna karşılık `convincing_trigger` alanında doğrudan İSS raporu isteyen `P17` ve `P18` başka temalara dağılmıştır. Model 30 personayı 5 başlığa tam bölüştürmeye çalışırken (`8+7+6+5+4=30`) kalan kayıtları son temaya sıkıştırmıştır.
2. **Teknik İmkansızlık Önerisi (1. Tema):** Özet rapor, web açılış sayfasında *"gerçek UDP/ICMP paket testleri ve MTR verilerini canlı gösterin"* aksiyonunu önermiştir. Oysa standart web tarayıcılarında güvenlik kısıtları nedeniyle raw ICMP ping veya MTR/traceroute çalıştırılamaz (ham veride `P26`'nın temel itirazı da tam olarak budur). Web tarafında dürüst karşılık HTTP/WebSocket/WebRTC ölçümüdür; gerçek UDP/ICMP/MTR ölçümleri ancak yerel mobil/masaüstü istemciyle sunulabilir.
3. **Veri Kalitesi / Dil Kayması (Token Drift):** `P09` kaydının `convincing_trigger` alanında modelin Türkçe üretim sırasında *"saniy一阵saniye"* şeklinde Çince karakter kaçırdığı tespit edilmiştir. Bu bulgu, LLM tabanlı nitel analiz çıktılarının doğrudan üretim/sunum ortamına alınmadan önce mutlaka insan denetiminden geçmesi gerektiğini somut biçimde kanıtlamaktadır.

### 7.5 Araştırma Sonrası Somut Ürün ve Pazarlama Kararları

| Odak Alanı | Dayandığı Veri Bulgusu | Alınan Somut Karar |
| :--- | :--- | :--- |
| **1. Çok Kanallı Mesajlaşma** | Oyuncular **A (%75–80)**, İSS odaklılar **B**, mobil çalışanlar **C (%67, en yüksek güven: 3,50)** | Oyun kanallarında **A**, İSS/forum kanallarında **B**, uzaktan çalışma kanallarında **C** başlığıyla ayrı açılış/reklam testleri yürütmek. |
| **2. İSS & Yurt Kanıt Raporu** | B'de `1,20` güven makası; `P07, P11, P14, P17, P18` doğrudan resmi/PDF çıktı istiyor | Uygulama ve web sonuç ekranına zaman damgalı, İSS/bağlantı bilgili, dışa aktarılabilir **PDF / teknik kanıt raporu** eklemek. |
| **3. Oyun Sunucusu / Bölge Ölçümü** | `P02, P05, P12, P13, P16` doğrudan Valorant/FACEIT (İstanbul–Frankfurt) hedefi istiyor | Kullanıcının tek tıkla doğrudan oyun sunucusuna veya en yakın bölge düğümüne (İstanbul / Frankfurt / EU) ping, jitter ve paket kaybı ölçümü yapabilmesini sağlamak. |
| **4. Sade Karar Katmanı (UX)** | `P03, P10, P29` teknik terimlerden çekiniyor; *"şimdi maç atılır mı?"* net yanıtı arıyor | Teknik grafiklerin üstünde tek bakışta okunan **"Şu an Maça Girilir / Riskli / Mobil Veriye Geç"** trafik ışığı karar rozeti sunmak. |
| **5. Teknik Şeffaflık & Açık Kaynak** | `P02, P16, P22, P26, P28` hız testi klonu ve veri gizliliği şüphesi taşıyor | Web (HTTP/RTT) ile Android (gerçek native UDP/SINR) ölçüm sınırlarını şeffafça açıklamak; ölçüm motoru için **açık kaynak** ve **no-log gizlilik** yaklaşımını değerlendirmek. |

---

## 8. Metodolojik Sınırlılıklar ve Sonraki Doğrulama Adımı

- **Sentetik Örneklem Sınırı:** Silicon Sampling, gerçek kullanıcı görüşmelerinin veya canlı A/B testlerinin **yerini almaz**; ancak 0 TL bütçeyle zayıf mesajları elemek, segment kırılımlarını ve kritik itirazları önceden görmek için yüksek hızlı bir **ön eleme (pre-testing)** katmanı sağlar.
- **Sonraki Adım (Canlı Kalibrasyon):** Bu araştırmadan çıkan 3 kanal mesajı (`A / B / C`) ve güven artırıcı unsurlar (*no-log gizlilik, şeffaf ölçüm metodu, tek bakışta karar rozeti*) ile Pingsy üzerinde gerçek trafikte canlı CTR ve test başlatma dönüşüm oranı ölçülerek sentetik skorlar kalibre edilecektir.
