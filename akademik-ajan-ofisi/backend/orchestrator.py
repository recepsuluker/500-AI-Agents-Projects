"""Orkestra Şefi: tüm bilgiyi tutan ortak 'kara tahta' (blackboard) ve iş akışı.

Akış:
 1. Şef, akademisyenin brifingini okur ve plan çıkarır (başlık, ana iddia, görevler, eksikler).
 2. Uzmanlar bağımlılık sırasına göre çalışır; bağımsız olanlar aynı anda yazar.
 3. Hakem makalenin tamamını denetler ve yapılandırılmış rapor verir.
 4. Şef raporu okur, hangi uzmanın neyi düzelteceğine karar verir. (En fazla MAX_ROUNDS tur.)
 5. Şef son makaleyi birleştirir.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, Field

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "config" / "agents.json").read_text("utf-8"))
EmitFn = Callable[[dict[str, Any]], Awaitable[None]]


# ---------- Yapılandırılmış çıktılar ----------
class Task(BaseModel):
    section: str
    instruction: str


class Plan(BaseModel):
    working_title: str = Field(description="Makalenin çalışma başlığı")
    main_claim: str = Field(description="Makalenin tek cümlelik ana iddiası")
    tasks: list[Task] = Field(description="Her bölüm için uzmana özel talimat")
    missing_info: list[str] = Field(description="Akademisyenin sağlaması gereken eksik bilgiler")


class Issue(BaseModel):
    section: str
    severity: Literal["yüksek", "orta", "düşük"]
    problem: str
    fix: str


class Review(BaseModel):
    score: int = Field(description="0-100 arası genel kalite ve tutarlılık puanı")
    approved: bool = Field(description="Makale yayına gönderilebilecek tutarlılıkta mı")
    summary: str
    issues: list[Issue]


class Decision(BaseModel):
    note: str = Field(description="Şefin ekibe kısa açıklaması")
    revisions: list[Task] = Field(description="Düzeltilecek bölümler ve talimatlar")


# ---------- Yardımcılar ----------
def brief_text(brief: dict[str, Any]) -> str:
    lang = brief.get("language") or "Türkçe"
    return (
        f"Konu: {brief.get('topic', '').strip()}\n"
        f"Araştırma sorusu / amaç: {brief.get('question', '').strip() or '-'}\n"
        f"Hedef dergi / biçim: {brief.get('journal', '').strip() or '-'}\n"
        f"Makale dili: {lang}\n\n"
        f"## Yöntem notları\n{brief.get('methods', '').strip() or '-'}\n\n"
        f"## Veriler ve sonuçlar\n{brief.get('results', '').strip() or '-'}\n\n"
        f"## Kullanılabilecek kaynaklar (yalnızca bunlar)\n{brief.get('references', '').strip() or '-'}\n"
    )


class Orchestrator:
    def __init__(self, llm, brief: dict[str, Any], emit: EmitFn, max_rounds: int = 2) -> None:
        self.llm = llm
        self.brief = brief
        self.emit = emit
        self.max_rounds = max_rounds
        self.conductor = CONFIG["conductor"]
        self.reviewer = CONFIG["reviewer"]
        self.writers = {w["section"]: w for w in CONFIG["writers"]}
        # Kara tahta: Şefin kontrol ettiği tek doğruluk kaynağı
        self.plan: Plan | None = None
        self.sections: dict[str, str] = {}
        self.reviews: list[Review] = []

    # --- olay yardımcıları (3D ofis bunlarla canlanır) ---
    async def status(self, agent: str, state: str, say: str = "") -> None:
        await self.emit({"type": "status", "agent": agent, "state": state, "say": say})

    async def send(self, frm: str, to: str, text: str) -> None:
        await self.emit({"type": "message", "from": frm, "to": to, "text": text})

    async def log(self, agent: str, text: str) -> None:
        await self.emit({"type": "log", "agent": agent, "text": text, "t": time.time()})

    # --- ana akış ---
    async def run(self) -> str:
        sef = self.conductor["id"]
        await self.status(sef, "thinking", "Brifingi okuyorum…")
        await self.log(sef, "Akademisyenin brifingi alındı, plan hazırlanıyor.")
        self.plan = await self.llm.structured(
            self.conductor["system"],
            brief_text(self.brief)
            + "\nBu brifinge göre makale planını çıkar. Görev bölümleri tam olarak şunlar olmalı: "
            + ", ".join(self.writers.keys()),
            Plan,
        )
        await self.emit({"type": "plan", "plan": self.plan.model_dump()})
        await self.log(sef, f"Plan hazır: “{self.plan.working_title}”")
        await self.status(sef, "idle", "Görevler dağıtıldı")

        await self.write_all()

        for rnd in range(1, self.max_rounds + 1):
            review = await self.review(rnd)
            if review.approved or not review.issues:
                break
            if rnd == self.max_rounds:
                await self.log(sef, "Tur sınırına ulaşıldı; kalan notlar raporda.")
                break
            decision = await self.decide(review)
            if not decision.revisions:
                break
            await self.revise(decision)

        return await self.assemble()

    async def write_all(self) -> None:
        """Bağımlılıkları hazır olan uzmanları dalgalar halinde paralel çalıştırır."""
        pending = list(self.writers.values())
        while pending:
            ready = [w for w in pending if all(d in self.sections for d in w["depends_on"])]
            if not ready:
                raise RuntimeError("agents.json içinde döngüsel bağımlılık var.")
            for w in ready:
                await self.send(self.conductor["id"], w["id"], f"{w['section']} görevi")
            await asyncio.gather(*(self.write_section(w) for w in ready))
            pending = [w for w in pending if w not in ready]

    def task_for(self, section: str) -> str:
        if self.plan:
            for t in self.plan.tasks:
                if t.section == section:
                    return t.instruction
        return ""

    async def write_section(self, w: dict[str, Any], revision: str | None = None) -> None:
        sid, section = w["id"], w["section"]
        await self.status(sid, "writing", "Düzeltiyorum…" if revision else "Yazıyorum…")
        context = "\n\n".join(f"### {d}\n{self.sections[d]}" for d in w["depends_on"] if d in self.sections)
        prompt = (
            f"BÖLÜM: {section}\n\n{brief_text(self.brief)}\n"
            f"Çalışma başlığı: {self.plan.working_title if self.plan else '-'}\n"
            f"Ana iddia: {self.plan.main_claim if self.plan else '-'}\n"
            f"Şefin talimatı: {self.task_for(section)}\n"
        )
        if context:
            prompt += f"\n## Önceki bölümler (tutarlı kal)\n{context}\n"
        if revision:
            prompt += f"\n## Mevcut taslağın\n{self.sections.get(section, '')}\n\n## DÜZELTME TALEBİ (Şeften)\n{revision}\n"
        prompt += (
            f"\nYalnızca '{section}' bölümünün metnini yaz; bölüm başlığı ekleme, açıklama yapma. "
            f"Dil: {self.brief.get('language') or 'Türkçe'}. Akademik üslup kullan."
        )
        await self.emit({"type": "section_start", "section": section, "agent": sid})

        async def on_delta(text: str) -> None:
            await self.emit({"type": "delta", "section": section, "text": text})

        try:
            self.sections[section] = await self.llm.write(w["system"], prompt, on_delta)
        except Exception as e:  # bir uzmanın hatası tüm akışı düşürmesin
            self.sections[section] = f"[HATA: {e}]"
            await self.log(sid, f"Hata: {e}")
        await self.emit({"type": "section", "section": section, "agent": sid, "text": self.sections[section]})
        await self.status(sid, "done", "Bitti ✓")
        await self.send(sid, self.conductor["id"], f"{section} teslim")
        await self.log(sid, f"{section} bölümü teslim edildi" + (" (düzeltildi)." if revision else "."))

    def paper_text(self) -> str:
        order = ["Özet"] + [s for s in self.writers if s != "Özet"]
        return "\n\n".join(f"## {s}\n{self.sections.get(s, '')}" for s in order)

    async def review(self, rnd: int) -> Review:
        hid, sef = self.reviewer["id"], self.conductor["id"]
        await self.send(sef, hid, "Tam taslak")
        await self.status(hid, "reviewing", f"{rnd}. tur denetim…")
        review = await self.llm.structured(
            self.reviewer["system"],
            f"{brief_text(self.brief)}\n# DENETLENECEK MAKALE\n{self.paper_text()}\n\n"
            "Bölüm adlarını tam olarak şunlardan seç: " + ", ".join(self.writers.keys()),
            Review,
        )
        self.reviews.append(review)
        await self.emit({"type": "review", "round": rnd, "review": review.model_dump()})
        verdict = "Onaylandı ✓" if review.approved else f"{len(review.issues)} sorun"
        await self.status(hid, "done", f"Puan {review.score} · {verdict}")
        await self.send(hid, sef, "Hakem raporu")
        await self.log(hid, f"{rnd}. tur: puan {review.score}/100, {verdict}. {review.summary}")
        return review

    async def decide(self, review: Review) -> Decision:
        sef = self.conductor["id"]
        await self.status(sef, "thinking", "Hakem raporunu değerlendiriyorum…")
        decision = await self.llm.structured(
            self.conductor["system"],
            f"# Makale\n{self.paper_text()}\n\n# Hakem raporu\n{review.model_dump_json(indent=2)}\n\n"
            "Hangi bölümlerin düzeltileceğine karar ver. Haklı olmayan eleştirileri reddedebilirsin. "
            "Bölüm adlarını tam olarak şunlardan seç: " + ", ".join(self.writers.keys()),
            Decision,
        )
        await self.log(sef, decision.note)
        await self.status(sef, "idle", "Düzeltmeler gönderildi")
        return decision

    async def revise(self, decision: Decision) -> None:
        jobs = []
        for r in decision.revisions:
            w = self.writers.get(r.section)
            if not w:
                continue
            await self.send(self.conductor["id"], w["id"], "Düzeltme talebi")
            jobs.append(self.write_section(w, revision=r.instruction))
        await asyncio.gather(*jobs)

    async def assemble(self) -> str:
        sef = self.conductor["id"]
        await self.status(sef, "writing", "Makaleyi birleştiriyorum…")
        title = self.plan.working_title if self.plan else self.brief.get("topic", "Makale")
        md = f"# {title}\n\n{self.paper_text()}\n"
        if self.plan and self.plan.missing_info:
            md += "\n---\n## Akademisyenin tamamlaması gerekenler\n" + "\n".join(f"- {m}" for m in self.plan.missing_info) + "\n"
        if self.reviews:
            last = self.reviews[-1]
            md += f"\n---\n## Son hakem notu (puan {last.score}/100)\n{last.summary}\n"
            md += "".join(f"- **{i.section}** ({i.severity}): {i.problem} → {i.fix}\n" for i in last.issues)
        await self.status(sef, "done", "Makale hazır! 🎉")
        await self.log(sef, "Makale tamamlandı ve akademisyene teslim edildi.")
        return md
