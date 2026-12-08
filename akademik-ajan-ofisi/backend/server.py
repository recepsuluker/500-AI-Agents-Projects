"""Web sunucusu: 3D ofisi sunar, çalıştırmaları başlatır ve olayları SSE ile canlı yayınlar.

Çalıştırma:  uvicorn backend.server:app --port 8000   (akademik-ajan-ofisi klasöründen)
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import canli
from .llm import make_llm
from .orchestrator import CONFIG, Orchestrator

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "ciktilar"
OUT.mkdir(exist_ok=True)

app = FastAPI(title="Akademik Ajan Ofisi")


@app.middleware("http")
async def only_local_pages(request: Request, call_next):
    """Başka web sitelerinin bu yerel sunucuya istek atmasını engeller (giriş/kurulum düğmeleri yerel çalışır)."""
    origin = request.headers.get("origin")
    if request.method != "GET" and origin:
        host = origin.split("://", 1)[-1].split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            return PlainTextResponse("Yalnızca yerel sayfadan erişilebilir.", status_code=403)
    return await call_next(request)
llm = make_llm()


class Brief(BaseModel):
    topic: str
    question: str = ""
    journal: str = ""
    language: str = "Türkçe"
    methods: str = ""
    results: str = ""
    references: str = ""
    max_rounds: int = 2


class Run:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.cond = asyncio.Condition()
        self.done = False
        self.markdown = ""
        self.start = 0  # yeni aboneler bu olaydan itibaren dinler (canlı kanal sıfırlanınca ilerler)

    async def emit(self, ev: dict[str, Any]) -> None:
        async with self.cond:
            self.events.append(ev)
            self.cond.notify_all()


RUNS: dict[str, Run] = {}
LIVE = canli.Live(Run)


@app.get("/api/config")
def config() -> dict[str, Any]:
    return {"agents": CONFIG, "demo": llm.demo, "model": getattr(llm, "model", "demo")}


# ---------- Claude hesabı (Claude Code'un kendi girişi) ----------
@app.get("/api/claude/status")
async def claude_status() -> dict[str, Any]:
    st = await canli.auth_status()
    st["officeConnected"] = time.time() - LIVE.connected_at < 600
    st["pluginInstalled"] = await canli.plugin_installed() if st.get("installed") else False
    st["folder"] = str(ROOT)
    return st


@app.post("/api/claude/install-plugin")
async def claude_install_plugin() -> dict[str, Any]:
    return await canli.install_plugin()


@app.post("/api/claude/login")
async def claude_login() -> dict[str, Any]:
    return await canli.start_login()


# ---------- Claude Code eklentisinden gelen canlı olaylar ----------
@app.post("/api/hook")
async def hook(request: Request) -> dict[str, bool]:
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "JSON bekleniyor")
    await LIVE.handle(payload)
    return {"ok": True}


@app.get("/api/live/events")
async def live_events() -> StreamingResponse:
    return sse(LIVE.run)


@app.get("/api/live/markdown")
def live_markdown() -> PlainTextResponse:
    if not LIVE.markdown:
        raise HTTPException(404, "Makale henüz hazır değil.")
    return PlainTextResponse(LIVE.markdown, media_type="text/markdown; charset=utf-8")


@app.post("/api/runs")
async def start(brief: Brief) -> dict[str, str]:
    if not brief.topic.strip():
        raise HTTPException(400, "Konu boş olamaz.")
    run_id = uuid.uuid4().hex[:10]
    run = RUNS[run_id] = Run()

    async def job() -> None:
        try:
            orch = Orchestrator(llm, brief.model_dump(), run.emit, max_rounds=max(1, min(brief.max_rounds, 4)))
            run.markdown = await orch.run()
            slug = re.sub(r"[^\w-]+", "-", brief.topic.lower())[:40].strip("-") or "makale"
            path = OUT / f"{time.strftime('%Y%m%d-%H%M')}-{slug}-{run_id[:4]}.md"
            path.write_text(run.markdown, "utf-8")
            await run.emit({"type": "done", "markdown": run.markdown, "file": path.name, "url": f"/api/runs/{run_id}/markdown"})
        except Exception as e:
            await run.emit({"type": "error", "text": f"{type(e).__name__}: {e}"})
        finally:
            run.done = True
            await run.emit({"type": "end"})

    asyncio.create_task(job())
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}/events")
async def events(run_id: str) -> StreamingResponse:
    run = RUNS.get(run_id)
    if not run:
        raise HTTPException(404, "Çalıştırma bulunamadı.")
    return sse(run)


def sse(run: Run) -> StreamingResponse:
    async def stream():
        i = run.start
        while True:
            async with run.cond:
                if i >= len(run.events):
                    try:
                        await asyncio.wait_for(run.cond.wait(), timeout=15)
                    except asyncio.TimeoutError:
                        pass
                batch = run.events[i:]
            if not batch:
                yield ": ping\n\n"
                continue
            for ev in batch:
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                if ev["type"] == "end":
                    return
            i += len(batch)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/runs/{run_id}/markdown")
def markdown(run_id: str) -> PlainTextResponse:
    run = RUNS.get(run_id)
    if not run or not run.markdown:
        raise HTTPException(404, "Makale henüz hazır değil.")
    return PlainTextResponse(run.markdown, media_type="text/markdown; charset=utf-8")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "index.html")


app.mount("/", StaticFiles(directory=ROOT / "frontend"), name="static")
