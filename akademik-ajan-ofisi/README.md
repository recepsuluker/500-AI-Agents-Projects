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

## Akademisyenin bilgisayarında kurulum (Claude aboneliği ile)

Ekip, **Claude Code içinde bir eklenti** olarak çalışır; kullanım akademisyenin kendi **Claude Pro/Max aboneliğinden** düşer. Giriş Claude Code'un kendi giriş ekranıyla yapılır, bu uygulama hiçbir şifre, token veya API anahtarı görmez.

**Gerekenler:** Python 3.10+ ve [Claude Code](https://claude.com/claude-code).

1. Paketi açın ve başlatın:
   - macOS / Linux: `./baslat.sh`
   - Windows: `baslat.bat` dosyasına çift tıklayın
   Tarayıcıda 3D ofis açılır (`http://127.0.0.1:8000`).
2. **Başla** sekmesinde **"🔐 Claude hesabımla giriş yap"** düğmesine basın. Claude'un giriş sayfası açılır; Pro/Max hesabınızla onaylayın. (Terminalden de yapılabilir: `claude auth login`)
3. **"⬇ Eklentiyi kur"** düğmesine basın. (Terminalden: `claude plugin marketplace add <bu klasör>` ve `claude plugin install akademik-ofis@akademik-ajan-ofisi`)
4. Makale klasörünüzde terminal açın ve yazın:
   ```bash
   claude "/akademik-ofis:makale"
   ```
   Şef konuyu, verileri ve kaynakları sorar; ekip çalışırken 3D ofis canlı hareket eder. Sonuç `makale/MAKALE.md` dosyasına yazılır ve ofisten de indirilebilir.

> Not: Bilgisayarda `ANTHROPIC_API_KEY` tanımlıysa Claude Code aboneliğin yerine o anahtarı kullanır. Ofis bu durumda uyarı gösterir.

### Makale klasörü

```
makale/
├── brifing.md          # akademisyenin bilgileri (Şef sorarak oluşturur)
├── plan.json           # Şefin planı
├── bolumler/           # her uzmanın bölümü
├── hakem/tur-N.json    # hakem raporları
└── MAKALE.md           # birleştirilmiş son makale
```

## Demo modu (Claude olmadan gösterim)

**Demo** sekmesinde **"Örnekle doldur"** ve **"▶ Demoyu çalıştır"**. Hazır metinlerle çalışır; müşteriye ofisi göstermek içindir. Demo hakemi bile kasıtlı bir tutarsızlığı (n=120 / n=118) yakalayıp düzelttirir.

İsterseniz `.env` dosyasına bir `ANTHROPIC_API_KEY` yazarak Demo sekmesini API üzerinden gerçek yazımla da çalıştırabilirsiniz (bu, aboneliğe değil API hesabına faturalanır).

## Yeni bir müşteriye uyarlama

Ajan kadrosunun tamamı tek bir dosyada: [`config/agents.json`](config/agents.json). Değiştirdikten sonra eklentiyi yeniden üretin:

```bash
python3 araclar/eklenti_olustur.py
```

- İsim, unvan, renk, masa konumu ve sistem talimatı değiştirilebilir.
- Yeni bir uzman eklemek için `writers` listesine bir kayıt ekleyin (`section` ve `depends_on` alanlarıyla). 3D ofis masayı otomatik oluşturur.
- Örnek uyarlamalar: tez danışmanlığı (bölüm bölüm tez), proje başvurusu (TÜBİTAK/AB: özgün değer, yöntem, yaygın etki), hakem yanıt mektubu, derleme makalesi.

## Dosya yapısı

```
akademik-ajan-ofisi/
├── config/agents.json      # ajan kadrosu (müşteriye göre değişen tek dosya)
├── eklenti/                # Claude Code eklentisi (agents.json'dan üretilir)
├── araclar/eklenti_olustur.py
├── .claude-plugin/marketplace.json
├── backend/
│   ├── orchestrator.py     # Orkestra Şefi: plan, paralel yazım, hakem döngüsü
│   ├── llm.py              # Claude istemcisi + demo istemcisi
│   ├── canli.py            # Claude hesabı, eklenti kurulumu, canlı ofis olayları
│   └── server.py           # FastAPI: API + canlı olay akışı (SSE)
├── frontend/
│   ├── index.html, style.css, app.js
│   ├── office.js           # three.js 3D ofis
│   └── vendor/             # three.js (yerel kopya, internet gerekmez)
├── baslat.sh / baslat.bat
└── requirements.txt
```

## Yol haritası (sonraki adımlar)

- [ ] PDF/Word yükleme (akademisyenin taslağı, veri tablosu, kaynakça)
- [ ] Gerçek literatür araması (web araması ile kaynak bulup akademisyene onaylatma)
- [ ] Word (.docx) çıktısı ve dergi şablonları
- [ ] Kullanıcı hesapları ve proje geçmişi (ticari sürüm için)
- [ ] Bir bölümü elle düzenleyip ekibe "buna göre güncelle" diyebilme
