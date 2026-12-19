/* DevForge "My Notes": a personal note for every page, in a panel that opens from the right edge.

   What it does
     A "My Notes" tab sits on the right edge of every lesson and chapter page. It opens a panel with
     two views: "This page" (one note per page, saved as you type) and "All notes" (every note,
     searchable, with links back to its page). Select text in the lesson and "Quote selection" adds
     it to the note. Notes can be exported as JSON or Markdown and imported again (newer copy wins).
     Pages with a note get a small mark in the left navigation. The "My library" page lists them too.

   Where notes are kept
     In this browser only: localStorage "devforge.notes", a map from page path (relative to the site
     root, the same key bookmarks use) to {title, course, text, created, updated}. Panel state (open,
     view) is in "devforge.notesUi".

   Moving to a backend later
     Everything goes through one asynchronous store with five methods:
       all() -> {key: note}, get(key) -> note|null, put(key, note), remove(key), merge({key: note}) -> count
     window.dfNotes.useStore(store) swaps in another implementation (for example one that calls an
     HTTP API); the panel, the library list, export and import keep working unchanged.

   Self-contained, no dependencies; works with Material for MkDocs instant navigation. The panel
   lives outside the article, so the page reader never reads notes aloud. */
(() => {
  "use strict";
  const ASSETS = new URL("..", document.currentScript.src);
  const SITE = new URL("..", ASSETS);
  const NOTES = "devforge.notes", UI = "devforge.notesUi";
  const SAVE_DELAY = 400;

  const read = (k, fallback) => { try { return JSON.parse(localStorage.getItem(k)) ?? fallback; } catch { return fallback; } };
  const write = (k, v) => localStorage.setItem(k, JSON.stringify(v));   // throws when storage is full: callers report it
  const pageKey = (href = location.href) =>
    decodeURI(new URL(href, location.href).pathname.slice(SITE.pathname.length)).replace(/index\.html$/, "");

  /* ---------- storage: the only part that knows where notes live ---------- */

  const localStore = {
    async all() { return read(NOTES, {}); },
    async get(key) { return read(NOTES, {})[key] || null; },
    async put(key, note) { const all = read(NOTES, {}); all[key] = note; write(NOTES, all); },
    async remove(key) { const all = read(NOTES, {}); delete all[key]; write(NOTES, all); },
    async merge(incoming) {                                   // keeps the newer copy of each note
      const all = read(NOTES, {});
      let n = 0;
      for (const [k, v] of Object.entries(incoming)) {
        if (!v || typeof v.text !== "string" || !v.text.trim()) continue;
        if (!all[k] || (v.updated || 0) > (all[k].updated || 0)) { all[k] = v; n++; }
      }
      write(NOTES, all);
      return n;
    },
  };
  let store = localStore;

  /* ---------- small helpers ---------- */

  /* Element builder: never uses innerHTML, so note text and titles cannot inject markup. */
  const h = (tag, props = {}, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (v == null || v === false) continue;
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "class") el.className = v;
      else if (k in el && typeof v !== "string") el[k] = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
    return el;
  };
  const SVG = {
    note: "M14,10H19.5L14,4.5V10M5,3H15L21,9V19A2,2 0 0,1 19,21H5C3.89,21 3,20.1 3,19V5C3,3.89 3.89,3 5,3M5,12V14H19V12H5M5,16V18H14V16H5Z",
    close: "M19,6.41L17.59,5L12,10.59L6.41,5L5,6.41L10.59,12L5,17.59L6.41,19L12,13.41L17.59,19L19,17.59L13.41,12L19,6.41Z",
  };
  const icon = (name) => {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
    const p = document.createElementNS(ns, "path"); p.setAttribute("d", SVG[name]); svg.append(p);
    return svg;
  };
  const when = (t) => {
    const d = new Date(t), today = new Date();
    return d.toDateString() === today.toDateString()
      ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
      : d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" });
  };
  const pageTitle = () => {
    const h1 = document.querySelector(".md-content article h1");
    return h1 ? h1.childNodes[0].textContent.trim() || h1.textContent.trim() : document.title;
  };
  const pageCourse = () => document.querySelector("[data-df-lesson]")?.dataset.course || pageKey().split("/")[0] || "";
  const download = (name, type, text) => {
    const a = h("a", { href: URL.createObjectURL(new Blob([text], { type })), download: name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  const stamp = () => new Date().toISOString().slice(0, 10);

  /* ---------- export and import ---------- */

  const exportJson = async () => JSON.stringify({ app: "devforge-notes", version: 1, exported: new Date().toISOString(), notes: await store.all() }, null, 2);
  const exportMarkdown = async () => {
    const rows = Object.entries(await store.all()).sort((a, b) => a[0].localeCompare(b[0]));
    return ["# My DevForge notes", ""].concat(rows.flatMap(([k, v]) =>
      [`## ${v.title}`, "", `<${new URL(k, SITE).href}> · updated ${new Date(v.updated).toISOString().slice(0, 16).replace("T", " ")}`, "", v.text.trim(), ""])).join("\n");
  };
  const importText = async (text) => {
    let data;
    try { data = JSON.parse(text); } catch { throw new Error("That file is not JSON exported from My Notes."); }
    const notes = data && data.app === "devforge-notes" ? data.notes : null;
    if (!notes || typeof notes !== "object") throw new Error("That file is not a My Notes export.");
    return store.merge(notes);
  };

  /* ---------- the notes list (panel's "All notes" and the library page) ---------- */

  const renderList = async (box, { query = "", compact = false } = {}) => {
    const q = query.trim().toLowerCase();
    const rows = Object.entries(await store.all())
      .filter(([, v]) => !q || (v.title + " " + v.text).toLowerCase().includes(q))
      .sort((a, b) => b[1].updated - a[1].updated);
    box.replaceChildren();
    if (!rows.length) {
      box.append(h("p", { class: "df-notes__empty" }, q ? "No note matches that search." :
        "No notes yet. Open My Notes on any lesson and start typing."));
      return 0;
    }
    box.append(h("ul", { class: "df-notes__list" }, rows.map(([k, v]) => h("li", {},
      h("a", { href: new URL(k, SITE).href, class: "df-notes__link" }, v.title || k),
      h("span", { class: "df-notes__when" }, (v.course ? v.course.replace(/-/g, " ") + " · " : "") + when(v.updated)),
      h("span", { class: "df-notes__snippet" }, v.text.trim().slice(0, compact ? 110 : 220) + (v.text.trim().length > (compact ? 110 : 220) ? "…" : ""))))));
    return rows.length;
  };

  const transferControls = (after) => {
    const file = h("input", { type: "file", accept: "application/json,.json", hidden: true });
    const msg = h("span", { class: "df-notes__status", "aria-live": "polite" });
    file.addEventListener("change", async () => {
      const f = file.files[0];
      file.value = "";
      if (!f) return;
      try { const n = await importText(await f.text()); msg.textContent = n === 1 ? "Imported 1 note" : `Imported ${n} notes`; after?.(); }
      catch (e) { msg.textContent = e.message; }
    });
    return h("div", { class: "df-notes__transfer" },
      h("button", { type: "button", class: "df-btn", onclick: async () => download(`devforge-notes-${stamp()}.json`, "application/json", await exportJson()) }, "Export JSON"),
      h("button", { type: "button", class: "df-btn", onclick: async () => download(`devforge-notes-${stamp()}.md`, "text/markdown", await exportMarkdown()) }, "Export Markdown"),
      h("button", { type: "button", class: "df-btn", onclick: () => file.click() }, "Import"),
      file, msg);
  };

  /* ---------- the panel ---------- */

  let ui = Object.assign({ open: false, view: "page" }, read(UI, {}));
  const saveUi = () => { try { write(UI, ui); } catch { /* ignore */ } };
  let el = null;          // {tab, panel, text, status, ...}; built once, kept across pages
  let current = null;     // {key, title, course, created} for the page on screen
  let timer = 0, dirty = false;

  const setStatus = (t) => { if (el) el.status.textContent = t; };

  const flush = async () => {
    clearTimeout(timer);
    if (!dirty || !current || !el) return;
    dirty = false;
    const text = el.text.value;
    const page = current;
    try {
      if (!text.trim()) { await store.remove(page.key); setStatus("Empty note removed"); }
      else {
        const now = Date.now();
        await store.put(page.key, { title: page.title, course: page.course, text, created: page.created || now, updated: now });
        page.created = page.created || now;
        setStatus("Saved " + when(now));
      }
    } catch (e) {
      dirty = true;
      setStatus(e && e.name === "QuotaExceededError" ? "Not saved: this browser's storage is full" : "Not saved: storage is not available");
    }
    paintMarks();
  };

  const build = () => {
    const tab = h("button", { type: "button", class: "df-notes-tab", "aria-expanded": "false", "aria-controls": "df-notes",
      title: "My Notes: your notes for this page", onclick: () => setOpen(true) }, icon("note"), h("span", {}, "My Notes"));
    const text = h("textarea", { class: "df-notes__text", "aria-label": "Your note for this page", spellcheck: "true",
      placeholder: "Write anything: what clicked, what to revise, questions to ask, links to follow up…" });
    const status = h("span", { class: "df-notes__status", "aria-live": "polite" });
    const count = h("span", { class: "df-notes__count" });
    const pageName = h("p", { class: "df-notes__page" });
    let armed = 0;
    const del = h("button", { type: "button", class: "df-btn df-notes__delete", onclick: async () => {
      if (!armed) {                                       // two clicks instead of a confirm() dialog
        del.textContent = "Click again to delete";
        armed = setTimeout(() => { armed = 0; del.textContent = "Delete note"; }, 3000);
        return;
      }
      clearTimeout(armed); armed = 0; del.textContent = "Delete note";
      text.value = ""; dirty = true; await flush(); setStatus("Note deleted"); counter();
    } }, "Delete note");
    const quote = h("button", { type: "button", class: "df-btn", title: "Select text in the lesson first",
      onmousedown: (e) => e.preventDefault(),            // keep the selection in the lesson
      onclick: () => quoteSelection() }, "Quote selection");
    const counter = () => {
      const words = (text.value.match(/\S+/g) || []).length;
      count.textContent = words ? (words === 1 ? "1 word" : words + " words") : "";
    };
    text.addEventListener("input", () => { dirty = true; counter(); setStatus("Saving…"); clearTimeout(timer); timer = setTimeout(flush, SAVE_DELAY); });
    text.addEventListener("blur", flush);

    const search = h("input", { type: "search", class: "df-notes__search", placeholder: "Search your notes", "aria-label": "Search your notes" });
    const list = h("div", { class: "df-notes__all" });
    search.addEventListener("input", () => renderList(list, { query: search.value, compact: true }));

    const viewBtn = (view, label) => h("button", { type: "button", role: "tab", class: "df-notes__view", "data-view": view,
      onclick: () => setView(view) }, label);
    const pageView = h("div", { class: "df-notes__pane", "data-pane": "page", role: "tabpanel" },
      pageName, text, h("div", { class: "df-notes__bar" }, quote, del), h("div", { class: "df-notes__foot" }, status, count));
    const allView = h("div", { class: "df-notes__pane", "data-pane": "all", role: "tabpanel" },
      search, list, transferControls(() => { renderList(list, { query: search.value, compact: true }); loadPage(); }),
      h("p", { class: "df-notes__hint" }, "Notes are kept in this browser only. Export them to back up or move to another device."));
    const panel = h("aside", { id: "df-notes", class: "df-notes", "aria-label": "My Notes", hidden: true },
      h("div", { class: "df-notes__head" },
        icon("note"), h("strong", {}, "My Notes"),
        h("div", { class: "df-notes__views", role: "tablist" }, viewBtn("page", "This page"), viewBtn("all", "All notes")),
        h("button", { type: "button", class: "df-notes__close", "aria-label": "Collapse My Notes", title: "Collapse (Esc)",
          onclick: () => setOpen(false) }, icon("close"))),
      pageView, allView);
    panel.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); setOpen(false); } });
    document.body.append(tab, panel);
    el = { tab, panel, text, status, pageName, list, search, counter };
  };

  const setView = (view) => {
    ui.view = view; saveUi();
    el.panel.querySelectorAll(".df-notes__view").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.view === view)));
    el.panel.querySelectorAll(".df-notes__pane").forEach((p) => { p.hidden = p.dataset.pane !== view; });
    if (view === "all") { flush().then(() => renderList(el.list, { query: el.search.value, compact: true })); }
  };

  const setOpen = (open, focus = true, remember = true) => {
    if (remember) { ui.open = open; saveUi(); }
    el.panel.hidden = !open;
    el.tab.hidden = open;
    el.tab.setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("df-notes-open", open);
    if (open) {
      setView(ui.view);
      if (focus) (ui.view === "page" ? el.text : el.search).focus({ preventScroll: true });
    } else {
      flush();
      if (focus) el.tab.focus({ preventScroll: true });
    }
  };

  const quoteSelection = () => {
    const sel = window.getSelection();
    const article = document.querySelector(".md-content article");
    const range = sel && sel.rangeCount ? sel.getRangeAt(0) : null;   // the range, not sel.toString(): that
    const node = range ? range.commonAncestorContainer : null;         // reports the textarea while it has focus
    const picked = range ? range.toString().replace(/\s+/g, " ").trim() : "";
    if (!picked || !article || !article.contains(node)) { setStatus("Select some text in the lesson first"); return; }
    const t = el.text, at = t.selectionStart ?? t.value.length;
    const before = t.value.slice(0, at), after = t.value.slice(at);
    const block = (before && !before.endsWith("\n\n") ? (before.endsWith("\n") ? "\n" : "\n\n") : "") + "> " + picked + "\n\n";
    t.value = before + block + after;
    t.selectionStart = t.selectionEnd = (before + block).length;
    sel.removeAllRanges();
    t.focus();
    t.dispatchEvent(new Event("input"));
  };

  /* Pages with a note get a mark in the left navigation. */
  const paintMarks = async () => {
    const all = await store.all();
    document.querySelectorAll(".md-sidebar--primary a.md-nav__link[href]").forEach((a) => {
      const u = new URL(a.href);
      a.classList.toggle("df-has-note", !u.hash && !!all[pageKey(u.href)]);
    });
    if (el) el.tab.classList.toggle("df-notes-tab--has", !!(current && all[current.key]));
  };

  const loadPage = async () => {
    if (!current || !el) return;
    const note = await store.get(current.key);
    el.pageName.textContent = current.title;
    el.text.value = note ? note.text : "";
    current.created = note ? note.created : 0;
    el.counter();
    setStatus(note ? "Last saved " + when(note.updated) : "");
    paintMarks();
  };

  /* ---------- the library page ---------- */

  const library = () => document.querySelectorAll("[data-df-notes]").forEach((box) => {
    const list = h("div");
    box.replaceChildren(list, transferControls(() => renderList(list)));
    renderList(list);
  });

  /* ---------- run on every (instant) navigation ---------- */

  const mount = async () => {
    await flush();                                       // a note being typed on the previous page
    library();
    const article = document.querySelector(".md-content article");
    const show = !!article && !document.querySelector(".df-hero") && !document.querySelector("[data-df-notes]");
    if (!show) {
      current = null;
      if (el) { el.tab.hidden = true; el.panel.hidden = true; document.body.classList.remove("df-notes-open"); }
      paintMarks();
      return;
    }
    if (!el) build();
    current = { key: pageKey(), title: pageTitle(), course: pageCourse(), created: 0 };
    await loadPage();
    const phone = matchMedia("(max-width: 44.9375em)").matches;   // there the panel covers the page
    setOpen(ui.open && !phone, false, !phone);
  };

  addEventListener("pagehide", () => { flush(); });
  addEventListener("storage", (e) => {                   // another tab changed the notes
    if (e.key !== NOTES || !el || !current) return;
    if (document.activeElement !== el.text && !dirty) loadPage();
    if (!el.panel.hidden && ui.view === "all") renderList(el.list, { query: el.search.value, compact: true });
  });

  window.dfNotes = {
    useStore(s) { store = s; mount(); },               // e.g. a store backed by an HTTP API
    store: () => store,
    exportJson, exportMarkdown, importText, flush,
    open: () => el && setOpen(true), close: () => el && setOpen(false),
  };

  window.document$ ? window.document$.subscribe(mount) : document.addEventListener("DOMContentLoaded", mount);
})();
