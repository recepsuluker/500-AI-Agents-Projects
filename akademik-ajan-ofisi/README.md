# 🎼 Akademik Ajan Ofisi

Akademisyenler için çok ajanlı makale yazım sistemi. Başında her şeyi kontrol eden bir **Orkestra Şefi**, altında bölüm uzmanları ve en sonda bir **Hakem** var. Ekip bir **3D sanal ofiste** çalışır: kimin yazdığını, kimin düşündüğünü ve belgelerin masalar arasında nasıl dolaştığını canlı izlersiniz.

Bu klasör kendi başına çalışır; deponun geri kalanına bağlı değildir.

## Ekip

| Ajan | Görevi |
|---|---|
| 🎼 **Orkestra Şefi** | Brifingi okur, başlığı, ana iddiayı ve her uzmanın görevini belirler. Hakem raporuna göre kimin neyi düzelteceğine karar verir. Son makaleyi birleştirir. |
| 📚 Literatür Uzmanı | Giriş ve literatür taraması (yalnızca verilen kaynaklarla) |
| 🧪 Yöntem Uzmanı | Materyal ve yöntem |
| 📊 Bulgular Uzmanı | Bulgular (sadece verilen sayılar) |
| 💬 Tartışma Uzmanı | Bulguları literatürle karşılaştırır |
| ✅ Sonuç Uzmanı | Sonuç ve öneriler |
| 📝 Özet Uzmanı | Yapılandırılmış özet ve anahtar kelimeler (en son yazılır) |
| 🔍 **Hakem** | Bütün makaleyi okur: sayılar bölümler arasında tutuyor mu, desteksiz iddia var mı, uydurma kaynak var mı? Puan verir ve sorunları Şefe raporlar. |

## Akış

```
Akademisyen brifingi ─► Şef: plan
                          │
          ┌───────────────┼───────────────┐   (bağımsız olanlar aynı anda yazar)
     Literatür         Yöntem
          │               │
          │           Bulgular
          └──────┬────────┘
             Tartışma ─► Sonuç ─► Özet
                          │
                       Hakem ──► Şef: karar ──► ilgili uzmanlara düzeltme
                          ▲                              │
                          └──────── (en fazla N tur) ────┘
                          │
                    Şef: son makale (.md)
```

## Akademik dürüstlük kuralları (sisteme gömülü)

- Ajanlar **yalnızca akademisyenin verdiği kaynakları** kullanır. Eksik kaynak gerekirse uydurmaz, `[KAYNAK GEREKLİ: …]` yazar.
- Sayılar **yalnızca brifingdeki verilerden** gelir. Eksik bilgi `[EKSİK BİLGİ: …]` diye işaretlenir.
- Şef, akademisyenin tamamlaması gereken eksikleri makalenin sonunda listeler.
- Çıktı bir **taslaktır**; akademisyen okuyup sahiplenmelidir.

## Çalıştırma

```bash
cd akademik-ajan-ofisi
cp .env.example .env        # ANTHROPIC_API_KEY'i yazın (boş bırakırsanız DEMO modunda çalışır)
./baslat.sh                 # http://localhost:8000
```

Elle çalıştırmak isterseniz:

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...          # yoksa demo modu
uvicorn backend.server:app --port 8000
```

Tarayıcıda **Brifing** sekmesinde **"Örnekle doldur"** ve ardından **"▶ Ekibi çalıştır"** düğmesine basın.

- **Demo modu:** API anahtarı yoksa hazır metinlerle çalışır. 3D ofisi ve akışı müşteriye göstermek için idealdir; demo hakemi bile kasıtlı bir tutarsızlığı (n=120 / n=118) yakalayıp düzelttirir.
- **Canlı mod:** Claude (`claude-opus-5-5`) ile gerçek yazım yapılır. Model ve düşünme derinliği `.env` içinden değiştirilebilir (`MODEL`, `WRITER_EFFORT`, `REVIEW_EFFORT`).

Biten makaleler `ciktilar/` klasörüne de kaydedilir.

## Yeni bir müşteriye uyarlama

Ajan kadrosunun tamamı tek bir dosyada: [`config/agents.json`](config/agents.json)

- İsim, unvan, renk, masa konumu ve sistem talimatı değiştirilebilir.
- Yeni bir uzman eklemek için `writers` listesine bir kayıt ekleyin (`section` ve `depends_on` alanlarıyla). 3D ofis masayı otomatik oluşturur.
- Örnek uyarlamalar: tez danışmanlığı (bölüm bölüm tez), proje başvurusu (TÜBİTAK/AB: özgün değer, yöntem, yaygın etki), hakem yanıt mektubu, derleme makalesi.

## Dosya yapısı

```
akademik-ajan-ofisi/
├── config/agents.json      # ajan kadrosu (müşteriye göre değişen tek dosya)
├── backend/
│   ├── orchestrator.py     # Orkestra Şefi: plan, paralel yazım, hakem döngüsü
│   ├── llm.py              # Claude istemcisi + demo istemcisi
│   └── server.py           # FastAPI: API + canlı olay akışı (SSE)
├── frontend/
│   ├── index.html, style.css, app.js
│   ├── office.js           # three.js 3D ofis
│   └── vendor/             # three.js (yerel kopya, internet gerekmez)
├── baslat.sh
└── requirements.txt
```

## Yol haritası (sonraki adımlar)

- [ ] PDF/Word yükleme (akademisyenin taslağı, veri tablosu, kaynakça)
- [ ] Gerçek literatür araması (web araması ile kaynak bulup akademisyene onaylatma)
- [ ] Word (.docx) çıktısı ve dergi şablonları
- [ ] Kullanıcı hesapları ve proje geçmişi (ticari sürüm için)
- [ ] Bir bölümü elle düzenleyip ekibe "buna göre güncelle" diyebilme
