"""Model katmanı: gerçek Claude istemcisi ve API anahtarı olmadan çalışan demo istemcisi.

İki istemci de aynı arayüzü sunar:
  - write(system, prompt, on_delta) -> str          : bölüm metnini akış halinde üretir
  - structured(system, prompt, schema) -> BaseModel : JSON şemasına uyan yanıt döndürür
"""
from __future__ import annotations

import asyncio
import os
import random
import re
from typing import Awaitable, Callable, Type, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)
DeltaFn = Callable[[str], Awaitable[None]]

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ClaudeLLM:
    """Anthropic Messages API üzerinden çalışan istemci."""

    demo = False

    def __init__(self) -> None:
        from anthropic import AsyncAnthropic

        self.client = AsyncAnthropic()
        self.model = os.getenv("MODEL", "claude-opus-5-5")
        self.writer_effort = os.getenv("WRITER_EFFORT", "medium")
        self.review_effort = os.getenv("REVIEW_EFFORT", "high")

    async def write(self, system: str, prompt: str, on_delta: DeltaFn) -> str:
        async with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=32000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": self.writer_effort},
            # Güvenlik sınıflandırıcısı yanlışlıkla reddederse istek uygun bir modelde tekrar çalışır.
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            async for text in stream.text_stream:
                await on_delta(text)
            final = await stream.get_final_message()
        if final.stop_reason == "refusal":
            raise RuntimeError("Model bu bölümü yazmayı reddetti.")
        return "".join(b.text for b in final.content if b.type == "text").strip()

    async def structured(self, system: str, prompt: str, schema: Type[T]) -> T:
        resp = await self.client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": self.review_effort},
            output_format=schema,
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise RuntimeError("Modelden yapılandırılmış yanıt alınamadı.")
        return resp.parsed_output


class DemoLLM:
    """API anahtarı yokken 3D ofisi ve akışı göstermek için sahte yanıtlar üretir."""

    demo = True

    def __init__(self) -> None:
        self.speed = float(os.getenv("DEMO_SPEED", "1.0"))

    async def _sleep(self, s: float) -> None:
        await asyncio.sleep(s / max(self.speed, 0.05))

    async def write(self, system: str, prompt: str, on_delta: DeltaFn) -> str:
        section = _find(r"BÖLÜM: (.+)", prompt) or "Bölüm"
        topic = _find(r"Konu: (.+)", prompt) or "çalışma konusu"
        revision = "DÜZELTME TALEBİ" in prompt
        text = _demo_section(section, topic, revision)
        await self._sleep(0.6)
        for word in re.findall(r"\S+\s*", text):
            await on_delta(word)
            await self._sleep(random.uniform(0.01, 0.035))
        return text.strip()

    async def structured(self, system: str, prompt: str, schema: Type[T]) -> T:
        await self._sleep(1.5)
        name = schema.__name__
        if name == "Plan":
            topic = _find(r"Konu: (.+)", prompt) or "çalışma"
            return schema.model_validate({
                "working_title": f"{topic}: Bir Değerlendirme Çalışması",
                "main_claim": "Çalışma, verilen veriler ışığında ana araştırma sorusuna yanıt arar.",
                "tasks": [
                    {"section": s, "instruction": f"{s} bölümünü akademisyenin notlarına sadık kalarak yaz."}
                    for s in ["Giriş ve Literatür", "Yöntem", "Bulgular", "Tartışma", "Sonuç", "Özet"]
                ],
                "missing_info": ["Etik kurul onay numarası", "Örneklem seçim ölçütlerinin ayrıntısı"],
            })
        if name == "Review":
            # Demo hakemi gerçekten metne bakar: Özet'teki sayı Bulgular'la uyuşmuyorsa reddeder.
            if "n=120" in prompt:
                return schema.model_validate({
                    "score": 72,
                    "approved": False,
                    "summary": "Genel yapı iyi; ancak Özet'teki katılımcı sayısı Bulgular ile uyuşmuyor ve Tartışma'da desteklenmeyen bir genelleme var.",
                    "issues": [
                        {"section": "Özet", "severity": "yüksek", "problem": "Özet'te n=120 yazıyor, Bulgular'da n=118.", "fix": "Sayıyı Bulgular ile eşitle (n=118)."},
                        {"section": "Tartışma", "severity": "orta", "problem": "Sonuçlar tüm Türkiye'ye genellenmiş; örneklem tek ilden.", "fix": "Genellemeyi örneklemle sınırla ve sınırlılıklara ekle."},
                    ],
                })
            return schema.model_validate({
                "score": 91, "approved": True,
                "summary": "Bölümler arası tutarlılık sağlandı. Kalan eksikler akademisyenin tamamlaması gereken bilgilerdir.",
                "issues": [],
            })
        if name == "Decision":
            return schema.model_validate({
                "note": "Hakemin iki tespiti yerinde. İlgili uzmanlara düzeltme gönderiyorum.",
                "revisions": [
                    {"section": "Özet", "instruction": "Katılımcı sayısını n=118 olarak düzelt."},
                    {"section": "Tartışma", "instruction": "Genellemeyi örneklemle sınırla, sınırlılıklara ekle."},
                ],
            })
        raise ValueError(name)


def _find(pattern: str, text: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def _demo_section(section: str, topic: str, revision: bool) -> str:
    n = "118"
    bodies = {
        "Giriş ve Literatür": f"{topic} son yıllarda alanyazında artan bir ilgi görmektedir (Yılmaz, 2021). Önceki çalışmalar konunun kuramsal çerçevesini ortaya koymuş, ancak uygulamadaki etkilerini sınırlı ölçüde incelemiştir (Demir ve Kaya, 2022). Özellikle yerel örneklemlerle yapılmış nicel çalışmaların azlığı dikkat çekmektedir [KAYNAK GEREKLİ: son beş yılın derleme çalışması].\n\nBu çalışma, söz konusu boşluğu doldurmayı ve alana yerel veriyle katkı sunmayı amaçlamaktadır.",
        "Yöntem": f"Araştırmada ilişkisel tarama deseni kullanılmıştır. Çalışma grubunu {n} katılımcı oluşturmaktadır. Veriler çevrim içi anket ile toplanmış, analizlerde betimsel istatistikler ve Pearson korelasyonu kullanılmıştır. Etik kurul onayı alınmıştır [EKSİK BİLGİ: onay numarası ve tarihi].",
        "Bulgular": f"Analize {n} katılımcının verisi dahil edilmiştir. Değişkenler arasında pozitif ve orta düzeyde anlamlı bir ilişki bulunmuştur (r = .42, p < .001).\n\n| Değişken | Ort. | SS |\n|---|---|---|\n| A | 3.71 | 0.62 |\n| B | 3.48 | 0.75 |",
        "Tartışma": "Bulunan orta düzeydeki ilişki, Yılmaz (2021) ile uyumludur. " + ("Ancak çalışma tek bir ilde yürütüldüğünden bulgular bu örneklemle sınırlı yorumlanmalıdır; bu durum çalışmanın temel sınırlılığıdır." if revision else "Bu sonuç, bulguların Türkiye genelinde geçerli olduğunu göstermektedir."),
        "Sonuç": "Bu çalışma, iki değişken arasında anlamlı bir ilişki olduğunu ortaya koymuştur. Gelecek çalışmaların farklı illerde ve boylamsal desenlerle yürütülmesi önerilmektedir.",
        "Özet": f"Amaç: Bu çalışma {topic} konusundaki ilişkileri incelemektedir. Yöntem: İlişkisel tarama deseniyle n={n if revision else '120'} katılımcıdan veri toplanmıştır. Bulgular: Değişkenler arasında orta düzeyde anlamlı ilişki saptanmıştır (r = .42). Sonuç: Bulgular yerel bağlamda alana katkı sunmaktadır.\n\nAnahtar Kelimeler: {topic}, ilişkisel tarama, nicel araştırma, korelasyon",
    }
    return bodies.get(section, f"{section} için demo metni.") + "\n"


def make_llm():
    if os.getenv("DEMO_MODE", "").lower() in ("1", "true", "evet"):
        return DemoLLM()
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN") or os.getenv("ANTHROPIC_PROFILE"):
        return ClaudeLLM()
    if os.path.isdir(os.path.expanduser("~/.config/anthropic")):
        return ClaudeLLM()
    return DemoLLM()
