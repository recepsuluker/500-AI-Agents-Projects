// 3D sanal ofis: her ajanın masası, avatarı, durum ışığı, konuşma balonu ve uçan belgeler.
import * as THREE from "three";
import { OrbitControls } from "/vendor/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "/vendor/CSS2DRenderer.js";

const STATE_COLORS = {
  idle: 0x64748b, thinking: 0xf5b301, writing: 0x3b82f6, reviewing: 0xf97316, done: 0x22c55e,
};

export class Office {
  constructor(container, config, onSelect) {
    this.container = container;
    this.onSelect = onSelect;
    this.agents = new Map();
    this.flights = [];
    this.clock = new THREE.Clock();

    const w = container.clientWidth, h = container.clientHeight;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.setSize(w, h);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    container.appendChild(this.renderer.domElement);

    this.labels = new CSS2DRenderer();
    this.labels.setSize(w, h);
    Object.assign(this.labels.domElement.style, { position: "absolute", top: "0", pointerEvents: "none" });
    container.appendChild(this.labels.domElement);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0b1020);
    this.scene.fog = new THREE.Fog(0x0b1020, 24, 42);

    this.camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 100);
    this.camera.position.set(0, 11, 15);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.target.set(0, 0.6, -0.5);
    this.controls.enableDamping = true;
    this.controls.maxPolarAngle = Math.PI / 2.15;
    this.controls.minDistance = 6;
    this.controls.maxDistance = 30;

    this.buildRoom();
    this.addAgent(config.conductor, "conductor");
    config.writers.forEach((a) => this.addAgent(a, "writer"));
    this.addAgent(config.reviewer, "reviewer");

    this.raycaster = new THREE.Raycaster();
    this.renderer.domElement.addEventListener("pointerdown", (e) => (this._down = [e.clientX, e.clientY]));
    this.renderer.domElement.addEventListener("pointerup", (e) => this.pick(e));
    new ResizeObserver(() => this.resize()).observe(container);
    this.renderer.setAnimationLoop(() => this.tick());
  }

  // ---------- Oda ----------
  buildRoom() {
    const s = this.scene;
    s.add(new THREE.HemisphereLight(0xbfd4ff, 0x1a1408, 0.9));
    const sun = new THREE.DirectionalLight(0xffffff, 1.6);
    sun.position.set(6, 14, 8);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -14, right: 14, top: 14, bottom: -14 });
    s.add(sun);
    const warm = new THREE.PointLight(0xffc27a, 25, 14);
    warm.position.set(0, 4.5, -4);
    s.add(warm);

    // zemin: ahşap parke dokusu
    const floorTex = new THREE.CanvasTexture(woodCanvas());
    floorTex.wrapS = floorTex.wrapT = THREE.RepeatWrapping;
    floorTex.repeat.set(4, 3);
    floorTex.colorSpace = THREE.SRGBColorSpace;
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(22, 16), new THREE.MeshStandardMaterial({ map: floorTex, roughness: 0.8 }));
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    s.add(floor);

    // halı
    const rug = new THREE.Mesh(new THREE.CircleGeometry(3.4, 64), new THREE.MeshStandardMaterial({ color: 0x1e2a5a, roughness: 1 }));
    rug.rotation.x = -Math.PI / 2;
    rug.position.set(0, 0.01, 0.2);
    rug.receiveShadow = true;
    s.add(rug);
    const ring = new THREE.Mesh(new THREE.RingGeometry(3.1, 3.25, 64), new THREE.MeshBasicMaterial({ color: 0xf5b301 }));
    ring.rotation.x = -Math.PI / 2;
    ring.position.set(0, 0.02, 0.2);
    s.add(ring);

    // duvarlar
    const wallMat = new THREE.MeshStandardMaterial({ color: 0x2a3358, roughness: 0.95 });
    const back = new THREE.Mesh(new THREE.BoxGeometry(22, 4.5, 0.2), wallMat);
    back.position.set(0, 2.25, -8);
    back.receiveShadow = true;
    s.add(back);
    for (const x of [-11, 11]) {
      const side = new THREE.Mesh(new THREE.BoxGeometry(0.2, 4.5, 16), wallMat);
      side.position.set(x, 2.25, 0);
      s.add(side);
    }
    // pencereler
    const winMat = new THREE.MeshBasicMaterial({ color: 0x7dd3fc });
    for (const x of [-8, -5, 5, 8]) {
      const win = new THREE.Mesh(new THREE.PlaneGeometry(2, 1.8), winMat);
      win.position.set(x, 2.6, -7.89);
      s.add(win);
      const frame = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.8, 0.05), new THREE.MeshStandardMaterial({ color: 0xe5e7eb }));
      frame.position.set(x, 2.6, -7.86);
      s.add(frame);
    }

    // büyük ekran (Şefin arkasında) — ilerleme ve başlık
    this.board = document.createElement("canvas");
    this.board.width = 1024; this.board.height = 384;
    this.boardTex = new THREE.CanvasTexture(this.board);
    this.boardTex.colorSpace = THREE.SRGBColorSpace;
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 2.1), new THREE.MeshBasicMaterial({ map: this.boardTex }));
    screen.position.set(0, 2.75, -7.85);
    s.add(screen);
    const bezel = new THREE.Mesh(new THREE.BoxGeometry(5.8, 2.3, 0.08), new THREE.MeshStandardMaterial({ color: 0x0a0a0a }));
    bezel.position.set(0, 2.75, -7.9);
    s.add(bezel);
    this.setBoard("Akademik Ajan Ofisi", "Brifing bekleniyor…", 0);
  }

  setBoard(title, sub, progress) {
    const c = this.board.getContext("2d");
    const g = c.createLinearGradient(0, 0, 1024, 384);
    g.addColorStop(0, "#0f1b4d"); g.addColorStop(1, "#1d0f3d");
    c.fillStyle = g; c.fillRect(0, 0, 1024, 384);
    c.fillStyle = "#f5b301"; c.font = "bold 30px system-ui"; c.fillText("🎼 ORKESTRA PANOSU", 40, 62);
    c.fillStyle = "#fff"; c.font = "bold 44px system-ui";
    wrapText(c, title, 40, 140, 944, 52, 2);
    c.fillStyle = "#a5b4fc"; c.font = "28px system-ui"; c.fillText(sub.slice(0, 60), 40, 280);
    c.fillStyle = "#26305e"; roundRect(c, 40, 310, 944, 28, 14); c.fill();
    c.fillStyle = "#22c55e"; roundRect(c, 40, 310, Math.max(28, 944 * progress), 28, 14); c.fill();
    this.boardTex.needsUpdate = true;
  }

  // ---------- Ajanlar ----------
  addAgent(a, kind) {
    const color = new THREE.Color(a.color);
    const g = new THREE.Group();
    g.position.set(...a.position);
    // masa merkeze baksın
    if (kind !== "conductor") g.lookAt(0, 0, 0.2);
    this.scene.add(g);

    const wood = new THREE.MeshStandardMaterial({ color: 0x8b5a2b, roughness: 0.6 });
    const dark = new THREE.MeshStandardMaterial({ color: 0x1f2937, roughness: 0.5 });

    if (kind === "conductor") {
      const podium = new THREE.Mesh(new THREE.CylinderGeometry(1.9, 2.1, 0.35, 48), new THREE.MeshStandardMaterial({ color: 0x3b2a12, roughness: 0.5 }));
      podium.position.y = 0.17;
      podium.receiveShadow = podium.castShadow = true;
      g.add(podium);
      const trim = new THREE.Mesh(new THREE.TorusGeometry(1.95, 0.04, 8, 64), new THREE.MeshBasicMaterial({ color: 0xf5b301 }));
      trim.rotation.x = Math.PI / 2;
      trim.position.y = 0.35;
      g.add(trim);
    }
    const base = kind === "conductor" ? 0.35 : 0;

    // masa
    const deskW = kind === "conductor" ? 2.4 : 1.8;
    const top = new THREE.Mesh(new THREE.BoxGeometry(deskW, 0.08, 0.9), wood);
    top.position.set(0, base + 0.78, 0.35);
    top.castShadow = top.receiveShadow = true;
    g.add(top);
    for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.78, 0.06), dark);
      leg.position.set(x * (deskW / 2 - 0.08), base + 0.39, 0.35 + z * 0.36);
      g.add(leg);
    }
    // monitör (arkası izleyiciye dönük; arkasında renkli LED şerit)
    const mon = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.55, 0.05), dark);
    mon.position.set(0, base + 1.15, 0.15);
    mon.castShadow = true;
    g.add(mon);
    const screenMat = new THREE.MeshBasicMaterial({ color: color.clone().multiplyScalar(0.35) });
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.82, 0.47), screenMat);
    screen.position.set(0, base + 1.15, 0.12);
    screen.rotation.y = Math.PI;
    g.add(screen);
    const led = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.04, 0.01), new THREE.MeshBasicMaterial({ color: STATE_COLORS.idle }));
    led.position.set(0, base + 1.0, 0.18);
    g.add(led);
    const stand = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.2, 0.08), dark);
    stand.position.set(0, base + 0.9, 0.15);
    g.add(stand);
    // kağıt yığını
    const papers = new THREE.Group();
    papers.position.set(deskW / 2 - 0.35, base + 0.83, 0.5);
    g.add(papers);

    // sandalye
    const chair = new THREE.Group();
    const seat = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.08, 0.55), dark);
    seat.position.y = 0.48;
    const backrest = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.6, 0.06), dark);
    backrest.position.set(0, 0.8, -0.27);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.45), dark);
    pole.position.y = 0.23;
    chair.add(seat, backrest, pole);
    chair.position.set(0, base, -0.55);
    chair.traverse((m) => (m.castShadow = true));
    g.add(chair);

    // avatar
    const avatar = new THREE.Group();
    const scale = kind === "conductor" ? 1.15 : 1;
    const shirt = new THREE.MeshStandardMaterial({ color, roughness: 0.55 });
    const skin = new THREE.MeshStandardMaterial({ color: 0xf1c27d, roughness: 0.7 });
    const body = new THREE.Mesh(new THREE.CapsuleGeometry(0.24, 0.42, 6, 16), shirt);
    body.position.y = 0.95;
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.2, 24, 16), skin);
    head.position.y = 1.48;
    const hair = new THREE.Mesh(new THREE.SphereGeometry(0.205, 24, 16, 0, Math.PI * 2, 0, Math.PI / 2.2), new THREE.MeshStandardMaterial({ color: 0x2b1d14 }));
    hair.position.y = 1.5;
    const eyeMat = new THREE.MeshBasicMaterial({ color: 0x111111 });
    const eyes = new THREE.Group();
    for (const x of [-0.07, 0.07]) {
      const e = new THREE.Mesh(new THREE.SphereGeometry(0.025, 8, 8), eyeMat);
      e.position.set(x, 1.5, 0.18);
      eyes.add(e);
    }
    const arms = [];
    for (const x of [-0.3, 0.3]) {
      const arm = new THREE.Mesh(new THREE.CapsuleGeometry(0.07, 0.38, 4, 8), shirt);
      arm.position.set(x, 1.0, 0.18);
      arm.rotation.x = -1.1;
      avatar.add(arm);
      arms.push(arm);
    }
    avatar.add(body, head, hair, eyes);
    if (kind === "conductor") {
      const baton = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.5), new THREE.MeshStandardMaterial({ color: 0xffffff }));
      baton.position.set(0, -0.25, 0);
      arms[1].add(baton);
      const bow = new THREE.Mesh(new THREE.ConeGeometry(0.07, 0.12, 3), new THREE.MeshStandardMaterial({ color: 0x111111 }));
      bow.rotation.z = Math.PI / 2;
      bow.position.set(0, 1.25, 0.24);
      avatar.add(bow);
    }
    avatar.scale.setScalar(scale);
    avatar.position.set(0, base, -0.5);
    avatar.traverse((m) => (m.castShadow = true));
    g.add(avatar);

    // durum halkası
    const statusRing = new THREE.Mesh(new THREE.RingGeometry(0.75, 0.9, 48), new THREE.MeshBasicMaterial({ color: STATE_COLORS.idle, transparent: true, opacity: 0.85 }));
    statusRing.rotation.x = -Math.PI / 2;
    statusRing.position.set(0, base + 0.03, -0.35);
    g.add(statusRing);

    // düşünme göstergesi (dönen noktalar)
    const think = new THREE.Group();
    for (let i = 0; i < 3; i++) {
      const d = new THREE.Mesh(new THREE.SphereGeometry(0.05, 8, 8), new THREE.MeshBasicMaterial({ color: 0xf5b301 }));
      d.position.set(Math.cos((i / 3) * Math.PI * 2) * 0.25, 0, Math.sin((i / 3) * Math.PI * 2) * 0.25);
      think.add(d);
    }
    think.position.set(0, base + 2.0 * scale, -0.5);
    think.visible = false;
    g.add(think);

    this.addProp(g, a.prop, color, base);

    // HTML etiket + balon
    const labelEl = document.createElement("div");
    labelEl.className = "agent-label";
    labelEl.style.setProperty("--c", a.color);
    for (const [tag, cls, txt] of [["div", "bubble", ""], ["span", "name", a.name], ["span", "role", a.title]]) {
      const el = document.createElement(tag);
      el.className = cls;
      el.textContent = txt;
      labelEl.appendChild(el);
    }
    const label = new CSS2DObject(labelEl);
    label.position.set(0, base + 2.15 * scale, -0.5);
    g.add(label);

    const agent = {
      cfg: a, kind, group: g, avatar, head, arms, screenMat, led, statusRing, think, papers,
      bubble: labelEl.querySelector(".bubble"), state: "idle", base, color, phase: Math.random() * 6,
    };
    avatar.traverse((m) => (m.userData.agentId = a.id));
    top.userData.agentId = a.id;
    this.agents.set(a.id, agent);
  }

  addProp(g, prop, color, base) {
    if (prop === "bookshelf") {
      const shelf = new THREE.Group();
      const frame = new THREE.Mesh(new THREE.BoxGeometry(1.2, 2, 0.35), new THREE.MeshStandardMaterial({ color: 0x5b3a1e }));
      frame.position.y = 1;
      shelf.add(frame);
      const palette = [0xef4444, 0x3b82f6, 0x22c55e, 0xf59e0b, 0xa855f7, 0xe5e7eb];
      for (let r = 0; r < 4; r++) for (let i = 0; i < 7; i++) {
        const hgt = 0.3 + Math.random() * 0.1;
        const b = new THREE.Mesh(new THREE.BoxGeometry(0.12, hgt, 0.25), new THREE.MeshStandardMaterial({ color: palette[(r * 7 + i) % palette.length] }));
        b.position.set(-0.45 + i * 0.15, 0.2 + r * 0.48 + hgt / 2, 0.06);
        shelf.add(b);
      }
      shelf.position.set(-1.6, base, -0.3);
      shelf.rotation.y = Math.PI / 2;
      shelf.traverse((m) => (m.castShadow = true));
      g.add(shelf);
    } else if (prop === "chart") {
      const board = new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.9, 0.04), new THREE.MeshStandardMaterial({ color: 0xf8fafc }));
      board.position.set(1.5, base + 1.4, -0.4);
      board.rotation.y = -0.6;
      g.add(board);
      [0.3, 0.55, 0.42, 0.7].forEach((hh, i) => {
        const bar = new THREE.Mesh(new THREE.BoxGeometry(0.16, hh, 0.02), new THREE.MeshBasicMaterial({ color }));
        bar.position.set(-0.4 + i * 0.27, -0.42 + hh / 2 + 0.05, 0.03);
        board.add(bar);
      });
      const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 1), new THREE.MeshStandardMaterial({ color: 0x334155 }));
      leg.position.set(1.5, base + 0.5, -0.4);
      g.add(leg);
    } else if (prop === "lamp") {
      const lampMat = new THREE.MeshBasicMaterial({ color: 0xf97316 });
      const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.12, 16, 16), lampMat);
      bulb.position.set(-0.7, base + 1.15, 0.55);
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.32), new THREE.MeshStandardMaterial({ color: 0x334155 }));
      pole.position.set(-0.7, base + 0.98, 0.55);
      const light = new THREE.PointLight(0xf97316, 0, 3);
      light.position.copy(bulb.position);
      g.add(bulb, pole, light);
      g.userData.lamp = { mat: lampMat, light };
    } else {
      const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.14, 0.32, 16), new THREE.MeshStandardMaterial({ color: 0xb45309 }));
      pot.position.set(1.3, base + 0.16, -0.6);
      const leaves = new THREE.Mesh(new THREE.IcosahedronGeometry(0.32, 1), new THREE.MeshStandardMaterial({ color: 0x15803d, flatShading: true }));
      leaves.position.set(1.3, base + 0.6, -0.6);
      pot.castShadow = leaves.castShadow = true;
      g.add(pot, leaves);
    }
  }

  // ---------- Dış API ----------
  setStatus(id, state, say) {
    const a = this.agents.get(id);
    if (!a) return;
    a.state = state;
    const c = STATE_COLORS[state] ?? STATE_COLORS.idle;
    a.statusRing.material.color.setHex(c);
    a.led.material.color.setHex(c);
    a.think.visible = state === "thinking" || state === "reviewing";
    a.screenMat.color.copy(a.color).multiplyScalar(state === "writing" ? 1 : 0.35);
    const lamp = a.group.userData.lamp;
    if (lamp) lamp.mat.color.setHex(state === "done" ? 0x22c55e : 0xf97316);
    if (say) this.say(id, say);
  }

  say(id, text, ms = 3800) {
    const a = this.agents.get(id);
    if (!a) return;
    a.bubble.textContent = text;
    a.bubble.classList.add("show");
    clearTimeout(a._bt);
    a._bt = setTimeout(() => a.bubble.classList.remove("show"), ms);
  }

  addPaper(id) {
    const a = this.agents.get(id);
    if (!a || a.papers.children.length > 8) return;
    const p = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.012, 0.4), new THREE.MeshStandardMaterial({ color: 0xffffff }));
    p.position.y = a.papers.children.length * 0.014;
    p.rotation.y = (Math.random() - 0.5) * 0.3;
    a.papers.add(p);
  }

  /** Bir ajandan diğerine belge uçurur (görsel mesajlaşma). */
  sendDoc(fromId, toId) {
    const A = this.agents.get(fromId), B = this.agents.get(toId);
    if (!A || !B) return;
    const from = new THREE.Vector3(), to = new THREE.Vector3();
    A.avatar.getWorldPosition(from); B.avatar.getWorldPosition(to);
    from.y += 1.3; to.y += 1.3;
    const doc = new THREE.Group();
    const sheet = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.02, 0.44), new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: A.color, emissiveIntensity: 0.35 }));
    doc.add(sheet);
    for (let i = 0; i < 4; i++) {
      const line = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.022, 0.025), new THREE.MeshBasicMaterial({ color: 0x94a3b8 }));
      line.position.z = -0.13 + i * 0.08;
      doc.add(line);
    }
    const glow = new THREE.PointLight(A.color, 3, 2.5);
    doc.add(glow);
    doc.position.copy(from);
    this.scene.add(doc);
    const dist = from.distanceTo(to);
    this.flights.push({ doc, from, to, t: 0, dur: 0.9 + dist * 0.09, arc: 1 + dist * 0.18, toId });
  }

  // ---------- Döngü ----------
  tick() {
    const dt = Math.min(this.clock.getDelta(), 0.05);
    const t = this.clock.elapsedTime;
    for (const a of this.agents.values()) {
      const p = t + a.phase;
      a.avatar.position.y = a.base + Math.sin(p * 1.5) * 0.01;
      a.head.rotation.set(0, 0, 0);
      a.arms.forEach((arm, i) => (arm.rotation.x = -1.1));
      if (a.state === "writing") {
        a.arms.forEach((arm, i) => (arm.rotation.x = -1.1 + Math.sin(p * 18 + i * Math.PI) * 0.12));
        a.head.rotation.x = 0.15 + Math.sin(p * 3) * 0.04;
        a.screenMat.color.copy(a.color).multiplyScalar(0.8 + Math.sin(p * 9) * 0.2);
      } else if (a.state === "thinking" || a.state === "reviewing") {
        a.head.rotation.y = Math.sin(p * 1.4) * 0.45;
        a.think.rotation.y += dt * 3;
        if (a.kind === "conductor") a.arms[1].rotation.x = -1.6 + Math.sin(p * 4) * 0.5;
      } else if (a.state === "done") {
        a.statusRing.material.opacity = 0.6 + Math.sin(p * 3) * 0.3;
      }
      const lamp = a.group.userData.lamp;
      if (lamp) lamp.light.intensity = a.state === "reviewing" ? 2 + Math.sin(t * 8) * 1.5 : a.state === "done" ? 1.5 : 0;
    }
    for (let i = this.flights.length - 1; i >= 0; i--) {
      const f = this.flights[i];
      f.t += dt / f.dur;
      const k = Math.min(f.t, 1);
      const e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      f.doc.position.lerpVectors(f.from, f.to, e);
      f.doc.position.y += Math.sin(Math.PI * e) * f.arc;
      f.doc.rotation.y += dt * 6;
      f.doc.rotation.z = Math.sin(k * Math.PI) * 0.4;
      if (k >= 1) {
        this.scene.remove(f.doc);
        f.doc.traverse((m) => { m.geometry?.dispose(); m.material?.dispose?.(); });
        this.flights.splice(i, 1);
        this.addPaper(f.toId);
      }
    }
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    this.labels.render(this.scene, this.camera);
  }

  pick(e) {
    if (!this._down || Math.hypot(e.clientX - this._down[0], e.clientY - this._down[1]) > 5) return;
    const r = this.renderer.domElement.getBoundingClientRect();
    const v = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    this.raycaster.setFromCamera(v, this.camera);
    const hit = this.raycaster.intersectObjects(this.scene.children, true).find((h) => h.object.userData.agentId);
    if (hit) this.onSelect?.(hit.object.userData.agentId);
  }

  resize() {
    const w = this.container.clientWidth, h = this.container.clientHeight;
    if (!w || !h) return;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
    this.labels.setSize(w, h);
  }
}

// ---------- küçük yardımcılar ----------
function woodCanvas() {
  const c = document.createElement("canvas");
  c.width = c.height = 512;
  const x = c.getContext("2d");
  for (let i = 0; i < 8; i++) {
    const l = 30 + Math.random() * 8;
    x.fillStyle = `hsl(28, 35%, ${l}%)`;
    x.fillRect(0, i * 64, 512, 64);
    x.fillStyle = "rgba(0,0,0,.25)";
    x.fillRect(0, i * 64, 512, 2);
    const off = Math.random() * 512;
    x.fillRect(off, i * 64, 2, 64);
    for (let k = 0; k < 20; k++) {
      x.fillStyle = `rgba(0,0,0,${Math.random() * 0.06})`;
      x.fillRect(0, i * 64 + Math.random() * 64, 512, 1);
    }
  }
  return c;
}

function roundRect(c, x, y, w, h, r) {
  c.beginPath();
  c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r);
  c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r);
  c.arcTo(x, y, x + w, y, r);
  c.closePath();
}

function wrapText(c, text, x, y, maxW, lh, maxLines) {
  const words = text.split(" ");
  let line = "", n = 0;
  for (const w of words) {
    const test = line ? line + " " + w : w;
    if (c.measureText(test).width > maxW && line) {
      c.fillText(line, x, y + n * lh);
      line = w;
      if (++n >= maxLines - 1) { line = words.slice(words.indexOf(w)).join(" "); break; }
    } else line = test;
  }
  while (c.measureText(line).width > maxW && line.length > 4) line = line.slice(0, -4) + "…";
  c.fillText(line, x, y + n * lh);
}
