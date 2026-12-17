/* DevForge interview planner: time left -> suggested roadmap -> edit -> saved plan with its own checklist.
   Data: assets/data/planner.json (lesson catalogue + data/planner.yml rules), written by hooks/devforge.py.
   State: localStorage "devforge.plan" (saved plan) and "devforge.planDraft" (plan being edited).
   Extension point: window.dfPlanner.register(name, async (request, data) => items) adds a roadmap
   provider (for example one backed by an agent); set window.dfPlanner.provider = name to use it. */
(() => {
  "use strict";
  const ASSETS = new URL("..", document.currentScript.src);
  const SITE = new URL("..", ASSETS);
  const PLAN = "devforge.plan", DRAFT = "devforge.planDraft";
  const PHASES = ["learn", "practise", "revise"];
  const PHASE_LABEL = { learn: "Learn", practise: "Practise", revise: "Revise" };
  const DAY = 86_400_000;

  const read = (k) => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
  const write = (k, v) => {
    try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ }
  };
  let dataPromise;
  const data = () => dataPromise ??= fetch(new URL("data/planner.json", ASSETS))
    .then((r) => { if (!r.ok) throw new Error("planner data " + r.status); return r.json(); })
    .catch((e) => { dataPromise = null; throw e; });

  /* Tiny element builder: never uses innerHTML, so titles can never inject markup. */
  const h = (tag, props = {}, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (v == null || v === false) continue;
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "class") el.className = v;
      else if (k in el && typeof v !== "string") el[k] = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    el.append(...kids.flat().filter((x) => x != null && x !== false));
    return el;
  };

  /* ---------- roadmap providers ---------- */
  const cost = (item, rules) => Math.max(10, Math.round((item.m * rules.study_factor) / 5) * 5);

  /** Default provider: walks the pick rules of data/planner.yml and fills the time budget. */
  const rulesProvider = async (req, { rules, items }) => {
    const budget = req.days * req.minutesPerDay;
    const plan = rules.plans.find((p) => p.max_days >= req.days) || rules.plans[rules.plans.length - 1];
    const chosen = new Map();
    let used = 0;
    for (const rule of plan.pick) {
      const cap = rule.share ? rule.share * budget : Infinity;   // optional: at most this share of the budget
      let ruleUsed = 0;
      for (const it of items) {
        if (chosen.has(it.u) || !req.focus.includes(it.f) || !it.u.startsWith(rule.match) || (rule.critical && !it.p)) continue;
        const c = cost(it, rules);
        if (used + c > budget || ruleUsed + c > cap) continue;
        used += c; ruleUsed += c;
        chosen.set(it.u, { u: it.u, t: it.t, f: it.f, s: it.s, min: c, phase: rule.phase || "learn", done: false });
      }
    }
    const order = new Map(items.map((it, i) => [it.u, i]));
    return [...chosen.values()].sort((a, b) =>
      PHASES.indexOf(a.phase) - PHASES.indexOf(b.phase) || order.get(a.u) - order.get(b.u));
  };
  const api = window.dfPlanner = {
    providers: { rules: rulesProvider },
    provider: "rules",
    register(name, fn) { this.providers[name] = fn; },
  };

  /* ---------- scheduling and summaries ---------- */
  const totals = (plan) => plan.items.reduce((s, it) => s + it.min, 0);
  const hours = (min) => (min / 60 >= 10 ? Math.round(min / 60) : Math.round(min / 6) / 10) + " h";
  const slots = (plan) => {
    const groups = [];
    let acc = 0;
    plan.items.forEach((it, index) => {
      const day = Math.min(plan.days, Math.floor(acc / plan.minutesPerDay) + 1);
      acc += it.min;
      const label = plan.days <= 14 ? `Day ${day}` : `Week ${Math.ceil(day / 7)}`;
      if (!groups.length || groups[groups.length - 1].label !== label) groups.push({ label, rows: [] });
      groups[groups.length - 1].rows.push({ it, index });
    });
    return groups;
  };
  const courseTitle = (d, f) => (d.courses.find((c) => c.slug === f) || { title: f }).title;
  const href = (u) => new URL(u, SITE).href;
  const fmtDate = (t) => new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

  /* ---------- views ---------- */
  const render = async (box) => {
    box.replaceChildren(h("p", { class: "df-planner__note" }, "Loading the planner…"));
    let d;
    try { d = await data(); } catch {
      box.replaceChildren(h("p", { class: "df-planner__note" }, "The planner could not load its data. Reload the page to try again."));
      return;
    }
    const saved = read(PLAN), draft = read(DRAFT);
    if (box.dataset.view === "form" || (!saved && !draft)) form(box, d);
    else if (draft && box.dataset.view !== "plan") editor(box, d, draft);
    else if (saved) planView(box, d, saved);
    else form(box, d);
  };
  const go = (box, view) => { box.dataset.view = view; render(box); };

  const form = (box, d) => {
    const r = d.rules;
    const days = h("select", { name: "days", id: "df-plan-days" },
      r.horizons.map((o) => h("option", { value: o.days, selected: o.days === r.default_days }, o.label)));
    const per = h("select", { name: "per", id: "df-plan-per" },
      r.per_day.map((o) => h("option", { value: o.minutes, selected: o.minutes === r.default_minutes }, o.label)));
    const boxes = d.courses.map((c) => h("label", { class: `df-planner__course df-cta--${c.accent}` },
      h("input", { type: "checkbox", name: "focus", value: c.slug, checked: true }), c.title));
    const status = h("p", { class: "df-planner__note", role: "status" });
    const saved = read(PLAN);
    box.replaceChildren(h("form", {
      class: "df-planner__form",
      onsubmit: async (e) => {
        e.preventDefault();
        const focus = [...e.target.querySelectorAll("input[name=focus]:checked")].map((i) => i.value);
        if (!focus.length) { status.textContent = "Choose at least one course."; return; }
        const req = { days: +days.value, minutesPerDay: +per.value, focus };
        status.textContent = "Building your roadmap…";
        try {
          const items = await (api.providers[api.provider] || rulesProvider)(req, d);
          write(DRAFT, { ...req, provider: api.provider, items, createdAt: Date.now(),
            daysLabel: days.selectedOptions[0].textContent, perLabel: per.selectedOptions[0].textContent });
          go(box, "edit");
        } catch (err) {
          status.textContent = "Could not build a roadmap: " + err.message;
        }
      },
    },
    h("div", { class: "df-planner__fields" },
      h("label", { for: "df-plan-days" }, "Time until your interview", days),
      h("label", { for: "df-plan-per" }, "Study time", per)),
    h("fieldset", { class: "df-planner__courses" }, h("legend", {}, "Courses to include"), boxes),
    h("div", { class: "df-planner__actions" },
      h("button", { type: "submit", class: "df-cta df-cta--main" }, "Suggest a roadmap"),
      saved && h("button", { type: "button", class: "df-cta", onclick: () => go(box, "plan") }, "Back to my saved plan")),
    status));
  };

  const editor = (box, d, draft) => {
    const budget = draft.days * draft.minutesPerDay, total = totals(draft);
    const save = () => { write(DRAFT, draft); go(box, "edit"); };
    const byTitle = new Map(d.items.map((it) => [`${it.t} (${it.s})`, it]));
    const input = h("input", { type: "text", id: "df-plan-add", list: "df-plan-topics", placeholder: "Search any lesson by title", autocomplete: "off" });
    const msg = h("span", { class: "df-planner__note", role: "status" });
    const add = () => {
      const it = byTitle.get(input.value.trim());
      if (!it) { msg.textContent = "Pick a lesson from the suggestions."; return; }
      if (draft.items.some((x) => x.u === it.u)) { msg.textContent = "That lesson is already in the plan."; return; }
      const at = draft.items.findIndex((x) => x.phase === "revise");
      draft.items.splice(at < 0 ? draft.items.length : at, 0,
        { u: it.u, t: it.t, f: it.f, s: it.s, min: cost(it, d.rules), phase: "learn", done: false });
      save();
    };
    const fit = total > budget
      ? h("strong", { class: "df-planner__over" }, ` About ${hours(total - budget)} more than your time allows: remove some topics or choose more study time.`)
      : null;
    box.replaceChildren(
      h("div", { class: "df-planner__head" },
        h("h3", {}, "Your draft roadmap"),
        h("p", { "aria-live": "polite" },
          `${draft.items.length} topics, about ${hours(total)} of study in ${draft.daysLabel} at ${draft.perLabel} (${hours(budget)} available).`, fit),
        h("p", { class: "df-planner__note" }, "Remove what you already know, add anything else, then save. The order is learn, practise, revise.")),
      list(d, draft, (row) => h("button", {
        type: "button", class: "df-btn", "aria-label": `Remove ${row.it.t}`,
        onclick: () => { draft.items.splice(row.index, 1); save(); },
      }, "Remove"), false),
      h("div", { class: "df-planner__add" },
        h("label", { for: "df-plan-add" }, "Add a topic"),
        input,
        h("datalist", { id: "df-plan-topics" },
          d.items.filter((it) => !draft.items.some((x) => x.u === it.u))
            .map((it) => h("option", { value: `${it.t} (${it.s})` }, courseTitle(d, it.f)))),
        h("button", { type: "button", class: "df-btn", onclick: add }, "Add"), msg),
      h("div", { class: "df-planner__actions" },
        h("button", {
          type: "button", class: "df-cta df-cta--main", disabled: !draft.items.length,
          onclick: () => {
            const old = read(PLAN);
            const doneBefore = new Set(old && old.createdAt === draft.createdAt ? old.items.filter((x) => x.done).map((x) => x.u) : []);
            draft.items.forEach((x) => { x.done = x.done || doneBefore.has(x.u); });
            write(PLAN, { ...draft, savedAt: Date.now(), interviewAt: draft.createdAt + draft.days * DAY });
            write(DRAFT, null);
            go(box, "plan");
          },
        }, "Done, save my plan"),
        h("button", { type: "button", class: "df-cta", onclick: () => { write(DRAFT, null); go(box, "form"); } }, "Start over")));
  };

  const planView = (box, d, plan) => {
    const done = plan.items.filter((x) => x.done).length;
    const left = Math.ceil((plan.interviewAt - Date.now()) / DAY);
    const when = left > 1 ? `${left} days left` : left === 1 ? "1 day left" : left === 0 ? "interview today" : "interview date passed";
    let confirmReset = false;
    const reset = h("button", {
      type: "button", class: "df-cta",
      onclick: (e) => {
        if (!confirmReset) { confirmReset = true; e.currentTarget.textContent = "Click again to delete this plan"; return; }
        write(PLAN, null); go(box, "form");
      },
    }, "Start a new plan");
    box.replaceChildren(
      h("div", { class: "df-planner__head" },
        h("h3", {}, "My interview plan"),
        h("p", {}, `Interview around ${fmtDate(plan.interviewAt)}, ${when}. ${done} of ${plan.items.length} topics complete, ${draftHours(plan)} of study remaining.`),
        h("progress", { max: plan.items.length, value: done, "aria-label": "Plan progress" })),
      list(d, plan, null, true, (row, checked) => {
        plan.items[row.index].done = checked;
        write(PLAN, plan);
        go(box, "plan");
      }),
      h("div", { class: "df-planner__actions" },
        h("button", {
          type: "button", class: "df-cta",
          onclick: () => { write(DRAFT, { ...plan, items: plan.items.map((x) => ({ ...x })) }); go(box, "edit"); },
        }, "Edit topics"),
        reset));
  };
  const draftHours = (plan) => hours(plan.items.filter((x) => !x.done).reduce((s, x) => s + x.min, 0));

  /** Grouped schedule. `action(row)` adds a control per row (editor); `checkable` adds a checkbox (saved plan). */
  const list = (d, plan, action, checkable, onCheck) => h("ol", { class: "df-planner__schedule" },
    slots(plan).map((g) => h("li", { class: "df-planner__slot" },
      h("h4", {}, g.label),
      h("ul", {}, g.rows.map((row) => {
        const id = `df-plan-${row.index}`;
        const link = h("a", { href: href(row.it.u) }, row.it.t);
        return h("li", { class: "df-planner__item" + (row.it.done ? " is-done" : "") },
          checkable && h("input", {
            type: "checkbox", id, checked: !!row.it.done, "aria-label": `Mark ${row.it.t} complete in my plan`,
            onchange: (e) => onCheck(row, e.target.checked),
          }),
          h("span", { class: `df-planner__phase df-planner__phase--${row.it.phase}` }, PHASE_LABEL[row.it.phase] || row.it.phase),
          h("span", { class: "df-planner__title" }, link,
            h("small", {}, `${courseTitle(d, row.it.f)} · ${row.it.s} · ${row.it.min} min`)),
          action && action(row));
      })))));

  const init = () => document.querySelectorAll("[data-df-planner]").forEach((box) => { delete box.dataset.view; render(box); });
  window.document$ ? window.document$.subscribe(init) : document.addEventListener("DOMContentLoaded", init);
})();
