/* DevForge client behaviour: diagrams, reading progress, bookmarks, completion, landing graph.
   No dependencies; all state stays in this browser's localStorage. */
(() => {
  "use strict";
  const script = document.currentScript;
  const ASSETS = new URL("..", script.src);          // .../assets/
  const SITE = new URL("..", ASSETS);                // site root, correct under any subpath
  const key = () => decodeURI(location.pathname.slice(SITE.pathname.length)).replace(/index\.html$/, "");

  /* ---------- storage ---------- */
  const load = (name) => { try { return JSON.parse(localStorage.getItem("devforge." + name)) || {}; } catch { return {}; } };
  const save = (name, v) => { try { localStorage.setItem("devforge." + name, JSON.stringify(v)); } catch { /* private mode */ } };

  /* ---------- mermaid (vendored, loaded only when a diagram nears the viewport) ---------- */
  let mermaidReady, seq = 0, observer;
  const loadMermaid = () => mermaidReady ??= new Promise((ok, fail) => {
    const s = document.createElement("script");
    s.src = new URL("js/vendor/mermaid.min.js", ASSETS);
    s.onload = () => ok(window.mermaid);
    s.onerror = fail;
    document.head.append(s);
  });
  const theme = () => {
    const dark = document.body.dataset.mdColorScheme === "slate";
    return {
      startOnLoad: false, securityLevel: "strict", theme: "base", fontFamily: "Inter, sans-serif",
      flowchart: { curve: "basis", htmlLabels: true }, sequence: { useMaxWidth: true, mirrorActors: false },
      themeVariables: dark ? {
        darkMode: true, background: "#10172b", primaryColor: "#1a2747", primaryTextColor: "#e4ebfa", primaryBorderColor: "#4d8dff",
        secondaryColor: "#231f45", tertiaryColor: "#0f2733", secondaryBorderColor: "#9b7bff", tertiaryBorderColor: "#22d3ee",
        lineColor: "#7f93bd", textColor: "#dfe7f6", clusterBkg: "#0d1425", clusterBorder: "#2c3b60", edgeLabelBackground: "#10172b",
        noteBkgColor: "#2b2440", noteTextColor: "#e9e2ff", noteBorderColor: "#9b7bff", actorBkg: "#1a2747", actorBorder: "#4d8dff",
        activationBkgColor: "#2b4176", signalColor: "#a9b9da", signalTextColor: "#dfe7f6", labelBoxBkgColor: "#1a2747",
        labelTextColor: "#e4ebfa", loopTextColor: "#dfe7f6", fontSize: "14px",
      } : {
        background: "#ffffff", primaryColor: "#e8effe", primaryTextColor: "#17203a", primaryBorderColor: "#3f76e0",
        secondaryColor: "#efeafe", tertiaryColor: "#e3f6fa", lineColor: "#5b6b8c", textColor: "#17203a", clusterBkg: "#f5f8fe",
        clusterBorder: "#c6d2ea", edgeLabelBackground: "#ffffff", noteBkgColor: "#f3eeff", noteBorderColor: "#8a68f0", fontSize: "14px",
      },
    };
  };
  const draw = async (el) => {
    el.dataset.src ??= el.textContent;
    el.dataset.state = "loading";
    try {
      const mermaid = await loadMermaid();
      mermaid.initialize(theme());
      const { svg } = await mermaid.render("df-m" + ++seq, el.dataset.src);
      el.innerHTML = svg;
      el.dataset.state = "done";
      el.tabIndex = 0;
      el.setAttribute("role", "button");
      el.setAttribute("aria-label", "Diagram, activate to enlarge");
    } catch (err) {
      el.textContent = el.dataset.src;               // readable fallback: the diagram source
      el.dataset.state = "error";
      console.error("[devforge] diagram failed", err);
    }
  };
  const zoom = (el) => {
    const d = document.createElement("dialog");
    d.className = "df-zoom";
    d.innerHTML = '<form method="dialog"><button class="df-btn">Close</button></form>';
    d.append(el.querySelector("svg").cloneNode(true));
    d.addEventListener("close", () => d.remove());
    d.addEventListener("click", (e) => e.target === d && d.close());
    document.body.append(d);
    d.showModal();
  };
  const diagrams = () => {
    observer?.disconnect();
    observer = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { observer.unobserve(e.target); draw(e.target); }
    }), { rootMargin: "500px" });
    document.querySelectorAll(".df-mermaid").forEach((el) => {
      observer.observe(el);
      el.onclick = () => el.dataset.state === "done" && zoom(el);
      el.onkeydown = (e) => { if ((e.key === "Enter" || e.key === " ") && el.dataset.state === "done") { e.preventDefault(); zoom(el); } };
    });
  };
  new MutationObserver(() => document.querySelectorAll('.df-mermaid[data-state="done"]').forEach(draw))
    .observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });

  /* ---------- reading progress ---------- */
  const bar = Object.assign(document.createElement("div"), { className: "df-progress" });
  bar.setAttribute("aria-hidden", "true");
  document.body.append(bar);
  let ticking = false;
  const progress = () => {
    ticking = false;
    const art = document.querySelector("[data-df-lesson]") && document.querySelector("article");
    if (!art) { bar.style.transform = "scaleX(0)"; return; }
    const r = art.getBoundingClientRect(), span = r.height - innerHeight;
    bar.style.transform = `scaleX(${span > 0 ? Math.min(1, Math.max(0, -r.top / span)) : 1})`;
  };
  addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(progress); } }, { passive: true });

  /* ---------- bookmarks and completion ---------- */
  const toggle = (btn, store, on, off) => {
    const paint = () => {
      const active = !!load(store)[key()];
      btn.setAttribute("aria-pressed", active);
      btn.textContent = active ? on : off;
    };
    btn.onclick = () => {
      const all = load(store), k = key();
      if (all[k]) delete all[k];
      else all[k] = {
        title: document.querySelector("article h1").childNodes[0].textContent.trim(),
        course: document.querySelector("[data-df-lesson]").dataset.course, at: Date.now(),
      };
      save(store, all); paint(); sidebar();
    };
    paint();
  };
  const sidebar = () => {
    const done = load("done");
    document.querySelectorAll(".md-sidebar--primary a.md-nav__link[href]").forEach((a) => {
      const u = new URL(a.href);
      a.classList.toggle("df-done", !u.hash && !!done[decodeURI(u.pathname.slice(SITE.pathname.length))]);
    });
  };
  const courseProgress = () => document.querySelectorAll(".df-course-progress").forEach((el) => {
    const total = +el.dataset.total;
    const n = Object.values(load("done")).filter((d) => d.course === el.dataset.course).length;
    el.innerHTML = `<span>${n} of ${total} lessons complete</span><progress max="${total}" value="${n}" aria-label="Course progress"></progress>`;
  });
  const library = () => document.querySelectorAll("[data-df-library]").forEach((box) => {
    const store = box.dataset.dfLibrary, all = load(store);
    const rows = Object.entries(all).sort((a, b) => b[1].at - a[1].at);
    box.replaceChildren();
    if (!rows.length) {
      box.append(Object.assign(document.createElement("p"), { textContent: box.dataset.empty }));
      return;
    }
    const ul = Object.assign(document.createElement("ul"), { className: "df-list" });
    for (const [k, v] of rows) {
      const li = document.createElement("li");
      const a = Object.assign(document.createElement("a"), { href: new URL(k, SITE).href, textContent: v.title });
      const b = Object.assign(document.createElement("button"), { className: "df-btn", type: "button", textContent: "Remove" });
      b.onclick = () => { const cur = load(store); delete cur[k]; save(store, cur); library(); sidebar(); };
      li.append(a, b); ul.append(li);
    }
    box.append(ul);
  });

  /* ---------- landing knowledge graph: 3D projection on a 2D canvas ---------- */
  let stopGraph;
  const graph = () => {
    stopGraph?.();
    const host = document.querySelector(".df-graph");
    if (!host) return;
    const nodes = JSON.parse(host.querySelector("script").textContent);
    const canvas = host.querySelector("canvas"), label = host.querySelector(".df-graph__label");
    const ctx = canvas.getContext("2d"), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const hue = { java: "#4d8dff", hld: "#9b7bff", lld: "#f5b454", ai: "#3ecf8e", beh: "#f472b6", lead: "#fb923c", spring: "#a3e635", jc: "#f87171", dsa: "#facc15", rev: "#22d3ee" };
    nodes.forEach((n, i) => {                         // Fibonacci sphere, spread evenly
      const y = 1 - (2 * (i + .5)) / nodes.length, r = Math.sqrt(1 - y * y), t = i * 2.39996;
      n.p = [r * Math.cos(t), y, r * Math.sin(t)];
    });
    const edges = [];
    nodes.forEach((n) => n.to.forEach((id) => edges.push([n, nodes.find((m) => m.id === id)])));
    let ry = .4, rx = -.25, drag = null, hover = null, raf = 0, moved = false, visible = true;
    let vel = 0, tiltX = 0, tiltY = 0, aimX = 0, aimY = 0, t0 = performance.now();
    const frame = () => {
      const w = host.clientWidth, h = host.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2);
      if (canvas.width !== (w * dpr | 0)) { canvas.width = w * dpr | 0; canvas.height = h * dpr | 0; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
      tiltX += (aimX - tiltX) * .06; tiltY += (aimY - tiltY) * .06;        // ease toward the cursor
      const R = Math.min(w * .4, h * .4), ay = ry + tiltY, ax = rx + tiltX, time = (performance.now() - t0) / 1000;
      const [cy, sy, cx, sx] = [Math.cos(ay), Math.sin(ay), Math.cos(ax), Math.sin(ax)];
      nodes.forEach((n) => {
        const [x, y, z] = n.p, x1 = x * cy + z * sy, z1 = z * cy - x * sy, y1 = y * cx - z1 * sx, z2 = z1 * cx + y * sx;
        const k = 3 / (3 - z2);
        n.x = w / 2 + x1 * R * k; n.y = h / 2 - 8 + y1 * R * k; n.d = (z2 + 1) / 2;
      });
      edges.forEach(([a, b]) => {
        const lit = hover && (a === hover || b === hover);
        ctx.strokeStyle = lit ? "#22d3ee" : `rgba(110,140,200,${.12 + .3 * Math.min(a.d, b.d)})`;
        ctx.lineWidth = lit ? 1.6 : 1; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      });
      const fg = getComputedStyle(document.body).getPropertyValue("--md-default-fg-color");
      [...nodes].sort((a, b) => a.d - b.d).forEach((n) => {
        const pulse = still ? 0 : Math.sin(time * 1.6 + n.p[0] * 6) * .6;
        ctx.globalAlpha = .35 + .65 * n.d; ctx.fillStyle = n === hover ? "#22d3ee" : hue[n.c];
        if (n === hover) { ctx.shadowColor = "#22d3ee"; ctx.shadowBlur = 18; }
        ctx.beginPath(); ctx.arc(n.x, n.y, Math.max(2, 3.5 + 4.5 * n.d + pulse + (n === hover ? 2.5 : 0)), 0, 7); ctx.fill();
        ctx.shadowBlur = 0;
        if (n.d > .55 || n === hover) {
          ctx.fillStyle = fg; ctx.globalAlpha = n === hover ? 1 : (n.d - .35) * 1.4;
          ctx.font = "600 12px Inter, sans-serif"; ctx.textAlign = "center"; ctx.fillText(n.t, n.x, n.y - 14);
        }
        ctx.globalAlpha = 1;
      });
      if (!drag && !still) { ry += vel; vel *= .95; if (!hover) ry += .0022; }    // inertia after a drag, then drift
      raf = visible && !still ? requestAnimationFrame(frame) : 0;
    };
    const paint = () => { if (!raf) raf = requestAnimationFrame(frame); };
    const pick = (e) => {
      const b = canvas.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top;
      return nodes.filter((n) => Math.hypot(n.x - x, n.y - y) < 20).sort((a, c) => c.d - a.d)[0] || null;
    };
    canvas.onpointerdown = (e) => { drag = [e.clientX, e.clientY]; moved = false; if (e.pointerType === "mouse") canvas.setPointerCapture(e.pointerId); };
    canvas.onpointermove = (e) => {
      if (drag) {
        const dx = e.clientX - drag[0], dy = e.clientY - drag[1];
        if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
        ry += dx * .008; vel = dx * .008; rx = Math.max(-1.2, Math.min(1.2, rx - dy * .008)); drag = [e.clientX, e.clientY];
      } else {
        const b = canvas.getBoundingClientRect();
        aimY = ((e.clientX - b.left) / b.width - .5) * .5; aimX = -((e.clientY - b.top) / b.height - .5) * .35;
        hover = pick(e); canvas.style.cursor = hover ? "pointer" : "grab"; label.textContent = hover ? "Open " + hover.t : label.dataset.hint; }
      if (still) paint();
    };
    canvas.onpointerup = (e) => { const n = !moved && pick(e); drag = null; if (n) location.href = new URL(n.u, SITE); };
    canvas.onpointerleave = canvas.onpointercancel = () => { drag = hover = null; aimX = aimY = 0; label.textContent = label.dataset.hint; if (still) paint(); };
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) paint(); });
    io.observe(host);
    const ro = new ResizeObserver(paint); ro.observe(host);
    stopGraph = () => { visible = false; cancelAnimationFrame(raf); io.disconnect(); ro.disconnect(); stopGraph = null; };
  };

  /* ---------- home motion: eased cursor glow, tilting cards, magnetic buttons, reveal on scroll ---------- */
  let stopMotion;
  const motion = () => {
    stopMotion?.();
    const hero = document.querySelector(".df-hero");
    if (!hero || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ac = new AbortController(), on = { signal: ac.signal, passive: true };
    const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;

    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); }
    }), { threshold: .12 });
    document.querySelectorAll(".df-sect, .df-track").forEach((el, i) => {
      el.classList.add("df-reveal");
      if (el.classList.contains("df-track")) el.style.transitionDelay = `0s,0s,0s,${(i % 3) * 70}ms,${(i % 3) * 70}ms`;
      io.observe(el);
    });
    if (!fine) { stopMotion = () => { ac.abort(); io.disconnect(); stopMotion = null; }; return; }

    const ring = document.body.appendChild(Object.assign(document.createElement("div"), { className: "df-cursor" }));
    let px = innerWidth / 2, py = innerHeight / 2, rx = px, ry = py, gx = 72, gy = 18, tx = 72, ty = 18, raf = 0;
    const loop = () => {
      rx += (px - rx) * .18; ry += (py - ry) * .18;                      // ring trails the pointer
      gx += (tx - gx) * .07; gy += (ty - gy) * .07;                      // glow follows more slowly
      ring.style.transform = `translate3d(${rx}px,${ry}px,0)`;
      hero.style.setProperty("--mx", gx + "%"); hero.style.setProperty("--my", gy + "%");
      const settled = Math.abs(px - rx) + Math.abs(py - ry) + Math.abs(tx - gx) + Math.abs(ty - gy) < .3;
      raf = settled ? 0 : requestAnimationFrame(loop);
    };
    const kick = () => { if (!raf) raf = requestAnimationFrame(loop); };
    addEventListener("pointermove", (e) => {
      px = e.clientX; py = e.clientY;
      ring.classList.add("is-on");
      ring.classList.toggle("is-link", !!e.target.closest?.("a, button, .df-track, canvas"));
      const b = hero.getBoundingClientRect();
      if (e.clientY < b.bottom) { tx = (e.clientX - b.left) / b.width * 100; ty = (e.clientY - b.top) / b.height * 100; }
      kick();
    }, on);
    document.addEventListener("pointerleave", () => ring.classList.remove("is-on"), on);

    document.querySelectorAll(".df-track").forEach((card) => {
      card.addEventListener("pointermove", (e) => {
        const b = card.getBoundingClientRect(), x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height;
        card.style.setProperty("--px", x * 100 + "%"); card.style.setProperty("--py", y * 100 + "%");
        card.style.setProperty("--ry", (x - .5) * 7 + "deg"); card.style.setProperty("--rx", (.5 - y) * 7 + "deg");
      }, on);
      card.addEventListener("pointerleave", () => { card.style.setProperty("--rx", "0deg"); card.style.setProperty("--ry", "0deg"); }, on);
    });

    document.querySelectorAll(".df-hero__courses .df-cta").forEach((btn) => {
      btn.addEventListener("pointermove", (e) => {
        const b = btn.getBoundingClientRect();
        btn.style.setProperty("--tx", (e.clientX - b.left - b.width / 2) * .18 + "px");
        btn.style.setProperty("--ty", (e.clientY - b.top - b.height / 2) * .25 + "px");
      }, on);
      btn.addEventListener("pointerleave", () => { btn.style.setProperty("--tx", "0px"); btn.style.setProperty("--ty", "0px"); }, on);
    });

    stopMotion = () => { ac.abort(); io.disconnect(); cancelAnimationFrame(raf); ring.remove(); stopMotion = null; };
  };

  /* ---------- run on every (instant) navigation ---------- */
  const init = () => {
    document.body.classList.toggle("df-home", !!document.querySelector(".df-hero"));
    document.querySelectorAll("[data-df-bookmark]").forEach((b) => toggle(b, "bookmarks", "Bookmarked", "Bookmark"));
    document.querySelectorAll("[data-df-done]").forEach((b) => toggle(b, "done", "Completed", "Mark complete"));
    diagrams(); sidebar(); courseProgress(); library(); graph(); motion(); progress();
  };
  window.document$ ? window.document$.subscribe(init) : document.addEventListener("DOMContentLoaded", init);
})();
