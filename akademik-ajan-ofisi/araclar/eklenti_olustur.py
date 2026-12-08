"""config/agents.json dosyasından Claude Code eklentisini üretir.

Kullanım:  python3 araclar/eklenti_olustur.py

Üretilenler:
  eklenti/.claude-plugin/plugin.json
  eklenti/agents/<uzman>.md          (her uzman ve Hakem için bir alt ajan)
  eklenti/skills/makale/SKILL.md     (Orkestra Şefi'nin iş akışı: /akademik-ofis:makale)
  eklenti/hooks/hooks.json           (3D ofise canlı olay gönderen kancalar)
  .claude-plugin/marketplace.json    (akademisyenin eklentiyi tek komutla kurması için)
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config" / "agents.json").read_text("utf-8"))
PLUGIN = "akademik-ofis"
VERSION = "1.0.0"
OUT = ROOT / "eklenti"

DOSYA_KURALI = """
## Çalışma kuralları (dosya protokolü)
- Proje klasöründeki `makale/` dizini ekibin ortak masasıdır.
- Önce `makale/brifing.md` (akademisyenin bilgileri) ve `makale/plan.json` (Şefin planı) dosyalarını oku.
- Uydurma kaynak, uydurma sayı, uydurma sonuç YASAK. Eksik kaynak için `[KAYNAK GEREKLİ: konu]`, eksik bilgi için `[EKSİK BİLGİ: ...]` yaz.
- Görevi bitirince Şefe yalnızca 1-2 cümlelik bir özet döndür; metnin tamamını yanıt olarak yazma, dosyaya yaz.
"""


def waves() -> list[list[dict]]:
    done: set[str] = set()
    pending = list(CFG["writers"])
    out = []
    while pending:
        ready = [w for w in pending if all(d in done for d in w["depends_on"])]
        if not ready:
            raise SystemExit("agents.json içinde döngüsel bağımlılık var")
        out.append(ready)
        done |= {w["section"] for w in ready}
        pending = [w for w in pending if w not in ready]
    return out


def file_of(section: str) -> str:
    return next(w["file"] for w in CFG["writers"] if w["section"] == section)


def frontmatter(name: str, desc: str, tools: str) -> str:
    return f"---\nname: {name}\ndescription: {json.dumps(desc, ensure_ascii=False)}\ntools: {tools}\nmodel: inherit\n---\n\n"


def writer_agent(w: dict) -> str:
    deps = "\n".join(f"- `makale/bolumler/{file_of(d)}` ({d})" for d in w["depends_on"]) or "- (yok)"
    return (
        frontmatter(w["id"], f"{CFG['conductor']['name']} tarafından çağrılır. Makalenin '{w['section']}' bölümünü yazar veya düzeltir.", "Read, Write, Edit, Glob")
        + f"# {w['name']} — {w['title']}\n\n{w['system']}\n"
        + DOSYA_KURALI
        + f"""
## Görevin
1. `makale/brifing.md` ve `makale/plan.json` dosyalarını oku. Plan içinde `"section": "{w['section']}"` olan talimatı uygula.
2. Tutarlı kalmak için şu bölümleri oku:
{deps}
3. Bölüm metnini `makale/bolumler/{w['file']}` dosyasına yaz. Dosyaya bölüm başlığı koyma; sadece metin.
4. Şef sana **DÜZELTME TALEBİ** gönderirse önce mevcut dosyayı oku, sadece istenen yeri düzelt ve dosyayı güncelle.
5. Makale dili brifingde ne yazıyorsa o dilde ve akademik üslupla yaz.
"""
    )


def reviewer_agent() -> str:
    r = CFG["reviewer"]
    files = "\n".join(f"- `makale/bolumler/{w['file']}` ({w['section']})" for w in CFG["writers"])
    sections = ", ".join(f'"{w["section"]}"' for w in CFG["writers"])
    return (
        frontmatter(r["id"], f"{CFG['conductor']['name']} tarafından çağrılır. Makalenin tamamını tutarlılık ve kalite açısından denetler, puanlı rapor yazar.", "Read, Write, Glob")
        + f"# {r['name']} — {r['title']}\n\n{r['system']}\n"
        + DOSYA_KURALI
        + f"""
## Görevin
1. `makale/brifing.md` ve şu bölümlerin hepsini oku:
{files}
2. Şef sana tur numarasını (N) verir. Raporunu **yalnızca geçerli JSON** olarak `makale/hakem/tur-N.json` dosyasına yaz:

```json
{{
  "score": 0,
  "approved": false,
  "summary": "Genel değerlendirme (2-3 cümle)",
  "issues": [
    {{"section": "Bölüm adı", "severity": "yüksek", "problem": "Sorun", "fix": "Somut düzeltme önerisi"}}
  ]
}}
```

- `score`: 0-100 arası tamsayı. `approved`: makale bölümler arası tutarlıysa ve ciddi sorun yoksa `true`.
- `section` şunlardan biri olmalı: {sections}
- `severity`: "yüksek", "orta" veya "düşük".
- Sadece gerçek sorunları yaz. Akademisyenin tamamlaması gereken `[EKSİK BİLGİ]` işaretleri tek başına onayı engellemez.
3. Şefe puanı ve sorun sayısını tek cümleyle bildir.
"""
    )


def conductor_skill() -> str:
    c, r = CFG["conductor"], CFG["reviewer"]
    steps = []
    for i, wave in enumerate(waves(), 1):
        names = ", ".join(f"`{PLUGIN}:{w['id']}` ({w['section']})" for w in wave)
        par = " — bunları **aynı mesajda paralel** başlat" if len(wave) > 1 else ""
        steps.append(f"   {i}. {names}{par}")
    sections = ", ".join(f'"{w["section"]}"' for w in CFG["writers"])
    order = [w for w in CFG["writers"] if w["section"] == "Özet"] + [w for w in CFG["writers"] if w["section"] != "Özet"]
    assemble = "\n".join(f"   - `## {w['section']}` + `makale/bolumler/{w['file']}`" for w in order)
    return f"""---
name: makale
description: "Akademik makale ekibini başlatır. {c['name']} brifingi okur, uzman alt ajanlara bölümleri yazdırır, {r['name']} ile denetler ve son makaleyi birleştirir. Kullanıcı makale yazmak, akademik taslak hazırlamak veya ekibi çalıştırmak istediğinde kullan."
argument-hint: "[konu veya ek not]"
---

# {c['name']}

{c['system']}

Sen bu oturumda ekibin şefisin. Bölümleri kendin yazmazsın; uzmanlara yazdırırsın, denetletirsin ve karar verirsin.
Kullanıcının ek notu: $ARGUMENTS

## 0. Brifing
- `makale/brifing.md` var mı bak. Yoksa akademisyene şu bilgileri sor (tek seferde, kısa bir liste halinde) ve cevaplarla dosyayı oluştur:
  Konu, araştırma sorusu/amaç, hedef dergi/biçim, makale dili, yöntem notları, veriler ve sonuçlar (sayılar), kullanılabilecek kaynaklar.
- Veriler veya kaynaklar boşsa uydurmayacağını, bu yerleri işaretleyeceğini akademisyene söyle.

## 1. Plan
`makale/plan.json` dosyasını yaz (geçerli JSON):
```json
{{"working_title": "...", "main_claim": "tek cümle", "tasks": [{{"section": "Bölüm adı", "instruction": "uzmana özel talimat"}}], "missing_info": ["akademisyenin tamamlaması gerekenler"]}}
```
`tasks` içinde şu bölümlerin her biri bir kez olmalı: {sections}

## 2. Yazım (Agent aracıyla, bu sırayla)
{chr(10).join(steps)}
Her uzmana kısa bir görev mesajı ver: "Plan ve brifinge göre bölümünü yaz." Bir dalga bitmeden sonrakine geçme.

## 3. Hakem döngüsü (en fazla 2 tur)
1. `{PLUGIN}:{r['id']}` ajanını "Tur N" mesajıyla çağır. Sonra `makale/hakem/tur-N.json` dosyasını oku.
2. `approved` true ise 4. adıma geç.
3. Değilse her sorunu değerlendir. Haklı bulduklarını ilgili uzmana **"DÜZELTME TALEBİ: ..."** mesajıyla gönder (birbirinden bağımsız düzeltmeleri paralel başlat). Haksız bulduğun eleştiriyi gerekçesiyle reddedebilirsin.
4. Sonra Hakemi bir sonraki tur numarasıyla tekrar çağır. 2. turdan sonra dur.

## 4. Birleştirme
`makale/MAKALE.md` dosyasını şu sırayla yaz (bölüm dosyalarının içeriğini aynen kopyala, değiştirme):
   - `# <working_title>`
{assemble}
   - `---` ve `## Akademisyenin tamamlaması gerekenler` (plan.json'daki missing_info ve metindeki [EKSİK BİLGİ]/[KAYNAK GEREKLİ] işaretleri)
   - `## Son hakem notu (puan X/100)` ve kalan sorunlar

## 5. Teslim
Akademisyene kısaca bildir: başlık, hakem puanı, tamamlaması gereken eksikler ve `makale/MAKALE.md` yolu.
Bu bir taslaktır; akademisyenin okuyup sahiplenmesi gerektiğini hatırlat.
"""


def hooks() -> dict:
    cmd = {"type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ofis_olay.py" 2>/dev/null || python "${CLAUDE_PLUGIN_ROOT}/scripts/ofis_olay.py" 2>/dev/null || true', "timeout": 5}
    every = [{"hooks": [cmd]}]
    return {"hooks": {
        "UserPromptSubmit": every,
        "SubagentStart": every,
        "SubagentStop": every,
        "PreToolUse": [{"matcher": "Agent|Task", "hooks": [cmd]}],
        "PostToolUse": [{"matcher": "Agent|Task|Write|Edit", "hooks": [cmd]}],
        "Stop": every,
    }}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    print("  ✓", path.relative_to(ROOT))


def main() -> None:
    print("Eklenti oluşturuluyor…")
    write(OUT / ".claude-plugin" / "plugin.json", json.dumps({
        "name": PLUGIN, "version": VERSION,
        "description": "Orkestra Şefi, bölüm uzmanları ve Hakemden oluşan akademik makale yazım ekibi. 3D ofiste canlı izlenir.",
        "author": {"name": "Akademik Ajan Ofisi"},
        "keywords": ["akademik", "makale", "multi-agent", "academic-writing"],
    }, ensure_ascii=False, indent=2) + "\n")
    for w in CFG["writers"]:
        write(OUT / "agents" / f"{w['id']}.md", writer_agent(w))
    write(OUT / "agents" / f"{CFG['reviewer']['id']}.md", reviewer_agent())
    write(OUT / "skills" / "makale" / "SKILL.md", conductor_skill())
    write(OUT / "hooks" / "hooks.json", json.dumps(hooks(), ensure_ascii=False, indent=2) + "\n")
    write(ROOT / ".claude-plugin" / "marketplace.json", json.dumps({
        "name": "akademik-ajan-ofisi",
        "owner": {"name": "Akademik Ajan Ofisi"},
        "description": "Akademisyenler için çok ajanlı makale yazım ekibi",
        "plugins": [{"name": PLUGIN, "source": "./eklenti", "description": "Akademik makale yazım ekibi", "version": VERSION}],
    }, ensure_ascii=False, indent=2) + "\n")
    print("Bitti.")


if __name__ == "__main__":
    main()
