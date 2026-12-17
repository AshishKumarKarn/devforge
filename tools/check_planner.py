#!/usr/bin/env python3
"""Drive the interview planner on the built home page in headless Chrome and check every step.

Steps: suggest a roadmap, remove a topic, add a topic, save, tick a topic, edit and re-save
(ticks survive), budgets per horizon, and that plan ticks never touch the per-lesson completion store.
Run after `mkdocs build`. Exit code 1 on any failure.
"""
import functools, http.server, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
CHROME = os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium") \
    or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

PROBE = r"""
<script>
(async () => {
  const out = {};
  const wait = (f, ms = 15000) => new Promise((ok, no) => {
    const t0 = Date.now(), i = setInterval(() => {
      let v; try { v = f(); } catch { v = null; }
      if (v) { clearInterval(i); ok(v); } else if (Date.now() - t0 > ms) { clearInterval(i); no(new Error("timeout waiting for " + f)); }
    }, 50);
  });
  const box = () => document.querySelector(".df-planner-sect [data-df-planner]");
  const items = () => box().querySelectorAll(".df-planner__item").length;
  try {
    localStorage.clear();
    await wait(() => box().querySelector("form"));
    box().querySelector("#df-plan-days").value = "30";
    box().querySelector("#df-plan-per").value = "120";
    box().querySelector("form button[type=submit]").click();
    await wait(() => /draft/.test(box().querySelector(".df-planner__head h3")?.textContent));
    out.suggested = items();
    out.summary = box().querySelector(".df-planner__head p").textContent;
    out.slots = [...box().querySelectorAll(".df-planner__slot h4")].map((x) => x.textContent);

    const firstTitle = box().querySelector(".df-planner__title a").textContent;
    box().querySelector(".df-planner__item .df-btn").click();
    await wait(() => items() === out.suggested - 1);
    out.removed = !JSON.parse(localStorage.getItem("devforge.planDraft")).items.some((x) => x.t === firstTitle);

    const option = box().querySelector("#df-plan-topics option");
    box().querySelector("#df-plan-add").value = option.value;
    [...box().querySelectorAll(".df-planner__add .df-btn")].pop().click();
    await wait(() => items() === out.suggested);
    out.added = JSON.parse(localStorage.getItem("devforge.planDraft")).items.some((x) => option.value.startsWith(x.t + " ("));

    [...box().querySelectorAll(".df-planner__actions button")].find((b) => /Done/.test(b.textContent)).click();
    await wait(() => /My interview plan/.test(box().querySelector(".df-planner__head h3")?.textContent));
    out.savedItems = JSON.parse(localStorage.getItem("devforge.plan")).items.length;
    out.draftCleared = localStorage.getItem("devforge.planDraft") === null;
    out.daysLeft = box().querySelector(".df-planner__head p").textContent;

    box().querySelector(".df-planner__item input[type=checkbox]").click();
    await wait(() => box().querySelector("progress")?.value === 1);
    out.ticked = JSON.parse(localStorage.getItem("devforge.plan")).items[0].done === true;
    out.lessonStoreUntouched = localStorage.getItem("devforge.done") === null;

    [...box().querySelectorAll(".df-planner__actions button")].find((b) => /Edit/.test(b.textContent)).click();
    await wait(() => /draft/.test(box().querySelector(".df-planner__head h3")?.textContent));
    [...box().querySelectorAll(".df-planner__actions button")].find((b) => /Done/.test(b.textContent)).click();
    await wait(() => /My interview plan/.test(box().querySelector(".df-planner__head h3")?.textContent));
    out.tickSurvivesEdit = JSON.parse(localStorage.getItem("devforge.plan")).items[0].done === true;

    const data = await (await fetch("assets/data/planner.json")).json();
    out.catalogue = data.items.length;
    out.horizons = [];
    for (const hz of data.rules.horizons) for (const per of [60, 120]) {
      const req = { days: hz.days, minutesPerDay: per, focus: data.courses.map((c) => c.slug) };
      const got = await window.dfPlanner.providers.rules(req, data);
      const minutes = got.reduce((s, x) => s + x.min, 0);
      out.horizons.push({ days: hz.days, per, topics: got.length, minutes, budget: hz.days * per,
        phasesOrdered: got.every((x, i) => i === 0 || ["learn", "practise", "revise"].indexOf(got[i - 1].phase) <= ["learn", "practise", "revise"].indexOf(x.phase)) });
    }
    const only = await window.dfPlanner.providers.rules({ days: 60, minutesPerDay: 120, focus: ["behavioural"] }, data);
    out.focusRespected = only.length > 0 && only.every((x) => x.f === "behavioural");

    let custom = false;
    window.dfPlanner.register("test", async () => { custom = true; return []; });
    window.dfPlanner.provider = "test";
    localStorage.removeItem("devforge.plan");
    box().dataset.view = "form";
    document$.next(document);
    await wait(() => box().querySelector("form"));
    box().querySelector("form button[type=submit]").click();
    await wait(() => custom);
    out.customProvider = custom;
  } catch (e) { out.error = String(e); }
  document.body.insertAdjacentHTML("beforeend", "<pre id='planner-result'></pre>");
  document.getElementById("planner-result").textContent = JSON.stringify(out);
})();
</script>
"""


def main():
    if not (SITE / "index.html").exists():
        sys.exit("site/ not built: run mkdocs build first")
    page = SITE / "planner-check.html"
    page.write_text((SITE / "index.html").read_text("utf-8").replace("</body>", PROBE + "</body>"), "utf-8")
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(SITE))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp}/p",
                                  "--window-size=1280,900", "--virtual-time-budget=60000", "--dump-dom",
                                  f"http://127.0.0.1:{srv.server_address[1]}/planner-check.html"],
                                 capture_output=True, text=True, timeout=180).stdout
    finally:
        srv.shutdown()
        page.unlink()
    m = re.search(r"<pre id=\"planner-result\">(.*?)</pre>", dom, re.S)
    if not m:
        sys.exit("FAIL planner probe produced no result")
    r = json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
    fails = []
    if "error" in r:
        fails.append(r["error"])
    for k in ("removed", "added", "draftCleared", "ticked", "lessonStoreUntouched", "tickSurvivesEdit",
              "focusRespected", "customProvider"):
        if r.get(k) is not True:
            fails.append(f"{k} is {r.get(k)}")
    if not r.get("suggested"):
        fails.append("no topics suggested")
    for hz in r.get("horizons", []):
        if hz["minutes"] > hz["budget"] or not hz["topics"] or not hz["phasesOrdered"]:
            fails.append(f"horizon {hz}")
    print(f"suggested {r.get('suggested')} topics for 1 month at 2 h/day: {r.get('summary', '')}")
    print(f"slots: {', '.join(r.get('slots', []))}")
    print(f"saved plan: {r.get('daysLeft', '')}")
    for hz in r.get("horizons", []):
        print(f"  {hz['days']:>3} days x {hz['per']:>3} min: {hz['topics']:>3} topics, {hz['minutes'] / 60:5.1f} of {hz['budget'] / 60:5.1f} h")
    for f in fails:
        print("FAIL", f)
    print(f"planner: {len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
