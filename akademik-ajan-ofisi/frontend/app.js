import { Office } from "/office.js";

const $ = (s) => document.querySelector(s);
const cfgRes = await fetch("/api/config").then((r) => r.json());
const CFG = cfgRes.agents;
const ALL = [CFG.conductor, ...CFG.writers, CFG.reviewer];
const byId = Object.fromEntries(ALL.map((a) => [a.id, a]));
const ORDER = ["Özet", ...CFG.writers.map((w) => w.section).filter((s) => s !== "Özet")];

$("#mode").textContent = cfgRes.demo ? "DEMO MODU (API anahtarı yok)" : `CANLI · ${cfgRes.model}`;
$("#mode").classList.add(cfgRes.demo ? "demo" : "live");

const office = new Office($("#office"), CFG, (id) => {
  const a = byId[id];
  if (a.section) { showTab("paper"); document.getElementById(secId(a.section))?.scrollIntoView({ behavior: "smooth" }); }
  else if (id === CFG.reviewer.id) showTab("review");
  else showTab("log");
  office.say(id, a.title, 2000);
});

// ---------- sekmeler ----------
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${name}`));
}
document.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));

// ---------- makale görünümü ----------
const secId = (s) => "sec-" + s.replace(/\W+/g, "_");
const buffers = {};
function ensureSection(section) {
  let el = document.getElementById(secId(section));
  if (el) return el;
  el = document.createElement("div");
  el.className = "sec";
  el.id = secId(section);
  const w = CFG.writers.find((x) => x.section === section);
  el.style.borderLeftColor = w?.color;
  const h = document.createElement("h2");
  h.textContent = section;
  const who = document.createElement("span");
  who.className = "who";
  who.textContent = w ? `· ${w.name}` : "";
  h.appendChild(who);
  const body = document.createElement("div");
  body.className = "body";
  el.append(h, body);
  // bölümleri makale sırasına göre yerleştir
  const paper = $("#paper");
  const idx = ORDER.indexOf(section);
  const next = [...paper.children].find((c) => ORDER.indexOf(c.dataset.section) > idx);
  el.dataset.section = section;
  paper.insertBefore(el, next || null);
  return el;
}

const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
function md(text) {
  const blocks = text.trim().split(/\n{2,}/);
  return blocks.map((b) => {
    const lines = b.split("\n");
    if (lines.length >= 2 && lines.every((l) => l.trim().startsWith("|"))) {
      const rows = lines.filter((l) => !/^\s*\|[\s:-|]+\|\s*$/.test(l));
      return "<table>" + rows.map((r, i) => "<tr>" + r.trim().replace(/^\||\|$/g, "").split("|")
        .map((c) => (i ? `<td>${inline(c.trim())}</td>` : `<th>${inline(c.trim())}</th>`)).join("") + "</tr>").join("") + "</table>";
    }
    return `<p>${lines.map(inline).join("<br>")}</p>`;
  }).join("");
}
function inline(s) {
  return esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/\*(.+?)\*/g, "<i>$1</i>")
    .replace(/\[(KAYNAK GEREKLİ|EKSİK BİLGİ|HATA)[^\]]*\]/g, (m) => `<mark>${m}</mark>`);
}

// ---------- akış kaydı ----------
function log(agentId, text) {
  const a = byId[agentId];
  const li = document.createElement("li");
  const time = document.createElement("time");
  time.textContent = new Date().toLocaleTimeString("tr-TR");
  const b = document.createElement("b");
  b.textContent = a ? a.name : agentId;
  b.style.color = a?.color;
  li.append(time, b, document.createTextNode(text));
  $("#log").prepend(li);
}

// ---------- örnek brifing ----------
$("#sample").onclick = () => {
  const f = $("#brief");
  f.topic.value = "Üniversite öğrencilerinde dijital okuryazarlık ve akademik başarı";
  f.question.value = "Dijital okuryazarlık düzeyi ile genel not ortalaması arasında ilişki var mıdır?";
  f.journal.value = "APA 7, eğitim bilimleri dergisi";
  f.methods.value = "İlişkisel tarama deseni. Bir devlet üniversitesinden 118 lisans öğrencisi (kolay ulaşılabilir örnekleme). Dijital Okuryazarlık Ölçeği (5'li Likert, 30 madde, α=.91). GNO öğrenci beyanı. SPSS 27, Pearson korelasyonu ve basit doğrusal regresyon.";
  f.results.value = "n=118 (72 kadın, 46 erkek). Dijital okuryazarlık ort=3.71, SS=0.62. GNO ort=2.94, SS=0.48. Pearson r=.42, p<.001. Regresyon: R²=.18, F(1,116)=25.4, p<.001, β=.42. Cinsiyete göre anlamlı fark yok: t(116)=1.12, p=.27.";
  f.references.value = "Yılmaz, A. (2021). Dijital okuryazarlık ve öğrenme. Eğitim ve Bilim, 46(205), 1-20.\nDemir, B., & Kaya, C. (2022). Yükseköğretimde dijital beceriler. Yükseköğretim Dergisi, 12(1), 33-48.\nNg, W. (2012). Can we teach digital natives digital literacy? Computers & Education, 59(3), 1065-1078.";
};

// ---------- çalıştırma ----------
let progressDone = 0, title = "Akademik Ajan Ofisi";
const totalSteps = CFG.writers.length + 2;
const phase = (t) => ($("#phase").textContent = t);

$("#brief").onsubmit = async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  data.max_rounds = Number(data.max_rounds);
  $("#start").disabled = true;
  $("#start").textContent = "Ekip çalışıyor…";
  $("#paper").innerHTML = "";
  $("#reviews").innerHTML = "";
  $("#log").innerHTML = "";
  $("#download").classList.add("hidden");
  $("#plan").classList.add("hidden");
  progressDone = 0;
  ALL.forEach((a) => office.setStatus(a.id, "idle"));

  const res = await fetch("/api/runs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  if (!res.ok) { alert((await res.json()).detail); resetBtn(); return; }
  const { run_id } = await res.json();
  phase("Şef plan hazırlıyor…");
  office.setBoard(data.topic, "Şef plan hazırlıyor…", 0.02);
  const es = new EventSource(`/api/runs/${run_id}/events`);
  es.onmessage = (m) => handle(JSON.parse(m.data), run_id, es);
  es.onerror = () => { if (es.readyState === EventSource.CLOSED) resetBtn(); };
};

function resetBtn() {
  $("#start").disabled = false;
  $("#start").textContent = "▶ Ekibi yeniden çalıştır";
}

function handle(ev, runId, es) {
  switch (ev.type) {
    case "status":
      office.setStatus(ev.agent, ev.state, ev.say);
      break;
    case "message":
      office.sendDoc(ev.from, ev.to);
      break;
    case "log":
      log(ev.agent, ev.text);
      break;
    case "plan": {
      title = ev.plan.working_title;
      const p = $("#plan");
      p.classList.remove("hidden");
      p.innerHTML = `<h3>📋 Şefin planı</h3><p><b>${esc(ev.plan.working_title)}</b></p><p class="muted">${esc(ev.plan.main_claim)}</p>` +
        (ev.plan.missing_info.length ? `<p><b>Sizden beklenen eksik bilgiler:</b></p><ul>${ev.plan.missing_info.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>` : "");
      $("#paper-title").textContent = title;
      office.setBoard(title, "Uzmanlar yazıyor…", 0.08);
      phase("Uzmanlar yazıyor…");
      break;
    }
    case "section_start": {
      buffers[ev.section] = "";
      const el = ensureSection(ev.section);
      el.classList.add("live");
      el.querySelector(".body").innerHTML = "";
      break;
    }
    case "delta": {
      buffers[ev.section] += ev.text;
      const el = ensureSection(ev.section);
      el.querySelector(".body").innerHTML = md(buffers[ev.section]);
      if ($("#tab-paper").classList.contains("active") && el.classList.contains("live")) {
        const tab = $("#tab-paper");
        if (tab.scrollHeight - tab.scrollTop - tab.clientHeight < 200) tab.scrollTop = tab.scrollHeight;
      }
      break;
    }
    case "section": {
      const el = ensureSection(ev.section);
      el.classList.remove("live");
      el.classList.add("flash");
      setTimeout(() => el.classList.remove("flash"), 1300);
      el.querySelector(".body").innerHTML = md(ev.text);
      progressDone++;
      const prog = Math.min(progressDone / totalSteps, 0.95);
      office.setBoard(title, `${ev.section} teslim edildi`, prog);
      break;
    }
    case "review": {
      const r = ev.review;
      const div = document.createElement("div");
      div.className = "card review";
      div.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center">
          <h3>${ev.round}. tur hakem raporu</h3><span class="score ${r.approved ? "ok" : "bad"}">${r.score}</span></div>
        <p>${r.approved ? "✅ Onaylandı" : "🔁 Düzeltme gerekli"} — ${esc(r.summary)}</p>` +
        r.issues.map((i) => `<div class="issue"><span class="sev ${esc(i.severity)}">${esc(i.severity)}</span><b>${esc(i.section)}</b>
          <div>${esc(i.problem)}</div><div class="muted">→ ${esc(i.fix)}</div></div>`).join("");
      $("#reviews").prepend(div);
      office.setBoard(title, `Hakem: ${r.score}/100 ${r.approved ? "✓" : "· düzeltme"}`, Math.min((progressDone + 1) / totalSteps, 0.95));
      phase(r.approved ? "Hakem onayladı, birleştiriliyor…" : "Düzeltmeler yapılıyor…");
      break;
    }
    case "done":
      $("#download").href = `/api/runs/${runId}/markdown`;
      $("#download").download = ev.file;
      $("#download").classList.remove("hidden");
      office.setBoard(title, "Makale hazır! 🎉", 1);
      phase("Tamamlandı ✓");
      showTab("paper");
      break;
    case "error":
      log(CFG.conductor.id, "⚠️ " + ev.text);
      phase("Hata oluştu");
      office.setStatus(CFG.conductor.id, "idle", "Bir sorun çıktı");
      break;
    case "end":
      es.close();
      resetBtn();
      break;
  }
}
