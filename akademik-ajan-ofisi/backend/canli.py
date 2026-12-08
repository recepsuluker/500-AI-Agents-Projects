"""Claude Code bağlantısı.

1) Hesap: Claude Code'un kendi giriş/durum komutlarını çalıştırır (`claude auth login --claudeai`,
   `claude auth status`). Kimlik bilgileri Claude Code'da kalır; bu uygulama hiçbir token görmez.
2) Canlı ofis: Eklentinin kancalarından gelen olayları 3D ofis olaylarına çevirir.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any

from .orchestrator import CONFIG

# ---------------------------------------------------------------- hesap
_login_proc: asyncio.subprocess.Process | None = None
_login_url: str | None = None


def claude_bin() -> str | None:
    return shutil.which("claude") or shutil.which("claude.exe")


def _clean_env() -> dict[str, str]:
    """API anahtarı ortamda varsa abonelik yerine API faturası kullanılır; giriş/durum için onu gizleriz."""
    env = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        env.pop(k, None)
    return env


async def auth_status() -> dict[str, Any]:
    exe = claude_bin()
    if not exe:
        return {"installed": False, "loggedIn": False}
    try:
        p = await asyncio.create_subprocess_exec(
            exe, "auth", "status", "--json",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=_clean_env(),
        )
        out, _ = await asyncio.wait_for(p.communicate(), timeout=15)
        data = json.loads(out.decode() or "{}")
    except Exception as e:
        return {"installed": True, "loggedIn": False, "error": str(e)}
    keep = ("loggedIn", "authMethod", "email", "subscriptionType", "orgName", "loginExpiresAt")
    res = {k: data[k] for k in keep if k in data}
    res["installed"] = True
    res["subscription"] = data.get("authMethod") == "claude.ai"
    res["apiKeyInEnv"] = bool(os.environ.get("ANTHROPIC_API_KEY"))
    res["loginRunning"] = _login_proc is not None and _login_proc.returncode is None
    return res


async def start_login() -> dict[str, Any]:
    """Claude aboneliği ile girişi başlatır. Tarayıcı açılır; kullanıcı claude.ai hesabıyla onaylar."""
    global _login_proc, _login_url
    exe = claude_bin()
    if not exe:
        return {"ok": False, "error": "Claude Code kurulu değil."}
    if _login_proc and _login_proc.returncode is None:
        return {"ok": True, "url": _login_url, "running": True}
    _login_url = None
    _login_proc = await asyncio.create_subprocess_exec(
        exe, "auth", "login", "--claudeai",
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        env=_clean_env(),
    )

    async def read_output(proc: asyncio.subprocess.Process) -> None:
        global _login_url
        assert proc.stdout
        async for raw in proc.stdout:
            m = re.search(r"https://\S+", raw.decode(errors="ignore"))
            if m and not _login_url:
                _login_url = m.group(0).rstrip(".,)")

    asyncio.create_task(read_output(_login_proc))
    for _ in range(30):  # giriş adresinin çıkmasını en fazla ~3 sn bekle
        if _login_url or _login_proc.returncode is not None:
            break
        await asyncio.sleep(0.1)
    return {"ok": True, "url": _login_url, "running": _login_proc.returncode is None}


# ---------------------------------------------------------------- canlı ofis
WRITERS = {w["id"]: w for w in CONFIG["writers"]}
FILE_TO_SECTION = {w["file"]: w["section"] for w in CONFIG["writers"]}
SEF, HAKEM = CONFIG["conductor"]["id"], CONFIG["reviewer"]["id"]
KNOWN = set(WRITERS) | {HAKEM}


def _agent_id(name: str | None) -> str | None:
    if not name:
        return None
    aid = name.split(":")[-1]
    return aid if aid in KNOWN else None


def _read(path: str, limit: int = 400_000) -> str | None:
    try:
        p = Path(path)
        if "makale" not in p.parts or p.suffix not in (".md", ".json") or p.stat().st_size > limit:
            return None
        return p.read_text("utf-8")
    except Exception:
        return None


class Live:
    """Claude Code oturumundan gelen olayları ofis olaylarına çevirir."""

    def __init__(self, run_factory) -> None:
        self.run_factory = run_factory
        self.run = run_factory()
        self.session: str | None = None
        self.active: set[str] = set()
        self.markdown = ""
        self.connected_at = 0.0

    async def emit(self, ev: dict[str, Any]) -> None:
        await self.run.emit(ev)

    async def reset(self, session: str) -> None:
        self.session, self.active, self.markdown = session, set(), ""
        await self.run.emit({"type": "reset"})
        self.run.start = len(self.run.events) - 1

    async def started(self, aid: str) -> None:
        if aid in self.active:
            return
        self.active.add(aid)
        await self.emit({"type": "message", "from": SEF, "to": aid, "text": "görev"})
        await self.emit({"type": "status", "agent": aid, "state": "reviewing" if aid == HAKEM else "writing",
                         "say": "Denetliyorum…" if aid == HAKEM else "Yazıyorum…"})
        await self.emit({"type": "status", "agent": SEF, "state": "idle", "say": ""})

    async def stopped(self, aid: str, text: str = "") -> None:
        if aid not in self.active:
            return
        self.active.discard(aid)
        await self.emit({"type": "status", "agent": aid, "state": "done", "say": "Bitti ✓"})
        await self.emit({"type": "message", "from": aid, "to": SEF, "text": "teslim"})
        if text:
            await self.emit({"type": "log", "agent": aid, "text": text[:400], "t": time.time()})

    async def handle(self, p: dict[str, Any]) -> None:
        self.connected_at = time.time()
        ev = p.get("hook_event_name", "")
        sid = p.get("session_id") or "?"
        if sid != self.session:
            await self.reset(sid)
            await self.emit({"type": "log", "agent": SEF, "text": "Claude Code oturumu bağlandı.", "t": time.time()})
        inside = _agent_id(p.get("agent_type"))
        tool = p.get("tool_name", "")
        ti = p.get("tool_input") or {}

        if ev == "UserPromptSubmit":
            await self.emit({"type": "status", "agent": SEF, "state": "thinking", "say": "Talimat alındı…"})
        elif ev == "SubagentStart" and (aid := _agent_id(p.get("agent_type"))):
            await self.started(aid)
        elif ev == "SubagentStop" and (aid := _agent_id(p.get("agent_type"))):
            await self.stopped(aid, p.get("last_assistant_message") or "")
        elif ev == "PreToolUse" and tool in ("Agent", "Task") and (aid := _agent_id(ti.get("subagent_type"))):
            await self.started(aid)
        elif ev == "PostToolUse" and tool in ("Agent", "Task") and (aid := _agent_id(ti.get("subagent_type"))):
            await self.stopped(aid)
        elif ev == "PostToolUse" and tool in ("Write", "Edit"):
            await self.file_written(ti.get("file_path") or "", inside)
        elif ev == "Stop" and not inside:
            await self.emit({"type": "status", "agent": SEF, "state": "done" if self.markdown else "idle", "say": ""})

    async def file_written(self, path: str, by: str | None) -> None:
        text = _read(path)
        if text is None:
            return
        name = Path(path).name
        if name == "brifing.md":
            await self.emit({"type": "log", "agent": SEF, "text": "Brifing kaydedildi.", "t": time.time()})
            await self.emit({"type": "status", "agent": SEF, "state": "thinking", "say": "Plan hazırlıyorum…"})
        elif name == "plan.json":
            try:
                plan = json.loads(text)
                plan.setdefault("missing_info", [])
                plan.setdefault("main_claim", "")
                await self.emit({"type": "plan", "plan": plan})
                await self.emit({"type": "status", "agent": SEF, "state": "idle", "say": "Görevler dağıtıldı"})
                await self.emit({"type": "log", "agent": SEF, "text": f"Plan hazır: “{plan.get('working_title', '')}”", "t": time.time()})
            except Exception:
                pass
        elif name in FILE_TO_SECTION:
            section = FILE_TO_SECTION[name]
            await self.emit({"type": "section", "section": section, "agent": by or "", "text": text})
            await self.emit({"type": "log", "agent": by or SEF, "text": f"{section} bölümü kaydedildi.", "t": time.time()})
        elif re.fullmatch(r"tur-(\d+)\.json", name):
            try:
                review = json.loads(text)
                review.setdefault("issues", [])
                review.setdefault("summary", "")
                rnd = int(re.findall(r"\d+", name)[0])
                await self.emit({"type": "review", "round": rnd, "review": review})
                verdict = "Onaylandı ✓" if review.get("approved") else f"{len(review['issues'])} sorun"
                await self.emit({"type": "status", "agent": HAKEM, "state": "done", "say": f"Puan {review.get('score')} · {verdict}"})
                await self.emit({"type": "status", "agent": SEF, "state": "thinking", "say": "Hakem raporunu okuyorum…"})
            except Exception:
                pass
        elif name == "MAKALE.md":
            self.markdown = text
            await self.emit({"type": "done", "markdown": text, "file": "MAKALE.md", "url": "/api/live/markdown"})
            await self.emit({"type": "status", "agent": SEF, "state": "done", "say": "Makale hazır! 🎉"})
            await self.emit({"type": "log", "agent": SEF, "text": f"Makale birleştirildi: {path}", "t": time.time()})


# ---------------------------------------------------------------- eklenti kurulumu
PLUGIN_ID = "akademik-ofis@akademik-ajan-ofisi"
ROOT = Path(__file__).resolve().parent.parent


async def _run(*args: str, timeout: float = 120) -> tuple[int, str]:
    exe = claude_bin()
    if not exe:
        return 127, "Claude Code kurulu değil."
    p = await asyncio.create_subprocess_exec(
        exe, *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT, env=_clean_env(),
    )
    out, _ = await asyncio.wait_for(p.communicate(), timeout=timeout)
    return p.returncode or 0, out.decode(errors="ignore")


async def plugin_installed() -> bool:
    try:
        code, out = await _run("plugin", "list", "--json", timeout=30)
        return code == 0 and any(p.get("id") == PLUGIN_ID and p.get("enabled") for p in json.loads(out))
    except Exception:
        return False


async def install_plugin() -> dict[str, Any]:
    """Eklentiyi bu klasörden kurar (yerel marketplace). Güncellemede de çalışır."""
    code, out = await _run("plugin", "marketplace", "add", str(ROOT))
    if code != 0 and "already" not in out.lower():
        return {"ok": False, "log": out[-1500:]}
    await _run("plugin", "marketplace", "update", "akademik-ajan-ofisi")
    code, out2 = await _run("plugin", "install", PLUGIN_ID)
    if code != 0 and "already" in out2.lower():
        code, out2 = await _run("plugin", "update", PLUGIN_ID)
    ok = await plugin_installed()
    return {"ok": ok, "log": (out + "\n" + out2)[-1500:]}
