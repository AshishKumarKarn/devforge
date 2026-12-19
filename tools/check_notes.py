#!/usr/bin/env python3
"""Exercise "My Notes" (docs/assets/js/notes.js) in headless Chrome against the built site.

On a lesson page it checks that the right-edge tab opens and collapses the panel (button and
Esc), that typing is saved to localStorage under the page's key with its title, that "Quote
selection" adds the selected lesson text as a quote, that the left navigation marks pages with a
note, that "All notes" lists and searches every note, that export and import work (the newer
copy wins, a foreign file is refused), that deleting needs a second click, and that the page
reader never reads the notes. On the library page it checks that the notes are listed there.

Run after `mkdocs build`:  python tools/check_notes.py
"""
import functools, html, http.server, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
CHROME = os.environ.get("CHROME") or next((c for c in (
    shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if c and pathlib.Path(c).exists()), None)
LESSON = "lld/02-problems/06-splitwise/index.html"
LIBRARY = "library/index.html"

SEED = r"""<script>
localStorage.clear();
localStorage.setItem("devforge.notes", JSON.stringify({
  "core-java/": {title: "Core Java", course: "core-java", text: "Seeded note about the JVM", created: 1000, updated: 1000},
  "kafka/": {title: "Kafka", course: "kafka", text: "Seeded note about partitions", created: 2000, updated: 2000}}));
</script>"""

PROBE_LESSON = r"""<script>
(function () {
  var r = {};
  function done() {
    var pre = document.createElement("pre"); pre.id = "df-test-result";
    pre.textContent = JSON.stringify(r); document.body.appendChild(pre);
  }
  function notes() { return JSON.parse(localStorage.getItem("devforge.notes") || "{}"); }
  var KEY = decodeURI(location.pathname).replace(/^\//, "");
  function later(ms, f) { setTimeout(function () { try { f(); } catch (e) { r.error = String(e && e.stack || e); done(); } }, ms); }
  // wait until notes.js has mounted (tab built and visible), not a fixed time: CI runners are slower
  function ready(cond, f, waited) {
    waited = waited || 0;
    if (cond() || waited >= 15000) return later(0, f);
    setTimeout(function () { ready(cond, f, waited + 50); }, 50);
  }
  ready(function () { var t = document.querySelector(".df-notes-tab"); return t && !t.hidden && window.dfNotes; }, function () {
    var tab = document.querySelector(".df-notes-tab"), panel = document.getElementById("df-notes");
    r.tabShown = !!tab && !tab.hidden && tab.textContent.indexOf("My Notes") >= 0;
    r.closedAtStart = !!panel && panel.hidden;
    tab.click();
    var text = panel.querySelector(".df-notes__text");
    r.opened = !panel.hidden && tab.hidden;
    r.focused = document.activeElement === text;
    r.pageName = panel.querySelector(".df-notes__page").textContent;
    r.h1 = document.querySelector("article h1").childNodes[0].textContent.trim();
    text.value = "First thought";
    text.dispatchEvent(new Event("input"));
    r.saving = panel.querySelector(".df-notes__status").textContent;
    later(700, function () {
      var n = notes()[KEY];
      r.saved = n ? {text: n.text, title: n.title, course: n.course} : null;
      r.savedStatus = panel.querySelector(".df-notes__status").textContent;
      r.words = panel.querySelector(".df-notes__count").textContent;
      // quote a selection from the lesson
      var p = Array.prototype.filter.call(document.querySelectorAll("article p"), function (x) {
        return x.firstChild && x.firstChild.nodeType === 3 && x.firstChild.nodeValue.trim().split(/\s+/).length > 4;
      })[0];
      var tn = p.firstChild, range = document.createRange();
      var start = tn.nodeValue.search(/\S/);
      range.setStart(tn, start); range.setEnd(tn, start + 20);
      r.quoted = range.toString().replace(/\s+/g, " ").trim();
      text.blur();                                   // a reader selecting lesson text leaves the note box
      window.getSelection().removeAllRanges(); window.getSelection().addRange(range);
      text.selectionStart = text.selectionEnd = text.value.length;
      var quote = Array.prototype.filter.call(panel.querySelectorAll("button"), function (b) { return b.textContent === "Quote selection"; })[0];
      quote.dispatchEvent(new MouseEvent("mousedown", {bubbles: true, cancelable: true}));
      quote.click();
      r.afterQuote = text.value;
      later(700, function () {
        r.savedQuote = (notes()[KEY] || {}).text;
        r.navMarks = document.querySelectorAll(".md-sidebar--primary a.md-nav__link.df-has-note").length;
        r.readerSegments = window.dfReader ? window.dfReader.segments().join(" ") : "";
        // all notes: list and search
        panel.querySelector('[data-view="all"]').click();
        later(300, function () {
          r.allCount = panel.querySelectorAll(".df-notes__all li").length;
          var search = panel.querySelector(".df-notes__search");
          search.value = "jvm"; search.dispatchEvent(new Event("input"));
          later(300, function () {
            r.searchCount = panel.querySelectorAll(".df-notes__all li").length;
            r.searchTitle = (panel.querySelector(".df-notes__all li a") || {}).textContent;
            // export: capture the file instead of downloading it
            var blobs = [];
            URL.createObjectURL = function (b) { blobs.push(b); return "blob:test"; };
            URL.revokeObjectURL = function () {};
            var exp = Array.prototype.filter.call(panel.querySelectorAll("button"), function (b) { return b.textContent === "Export JSON"; })[0];
            exp.click();
            later(300, function () {
              blobs[0].text().then(function (t) {
                var data = JSON.parse(t);
                r.exportApp = data.app; r.exportCount = Object.keys(data.notes).length;
                var incoming = {app: "devforge-notes", version: 1, notes: {
                  "kafka/": {title: "Kafka", course: "kafka", text: "Newer Kafka note", created: 2000, updated: Date.now()},
                  "core-java/": {title: "Core Java", course: "core-java", text: "Older JVM note", created: 1, updated: 1},
                  "redis/": {title: "Redis", course: "redis", text: "Imported Redis note", created: 5, updated: 5}}};
                return window.dfNotes.importText(JSON.stringify(incoming));
              }).then(function (n) {
                r.imported = n;
                var all = notes();
                r.afterImport = [all["kafka/"].text, all["core-java/"].text, all["redis/"] && all["redis/"].text].join("|");
                return window.dfNotes.importText('{"something": "else"}').then(function () { r.foreign = "accepted"; },
                  function (e) { r.foreign = e.message; });
              }).then(function () {
                // Esc collapses and remembers it
                panel.querySelector('[data-view="page"]').click();
                text.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}));
                r.escClosed = panel.hidden && !tab.hidden;
                r.uiSaved = JSON.parse(localStorage.getItem("devforge.notesUi")).open;
                r.tabHas = tab.classList.contains("df-notes-tab--has");
                // delete needs two clicks
                tab.click();
                var del = panel.querySelector(".df-notes__delete");
                del.click();
                r.deleteArmed = del.textContent;
                r.stillThere = !!notes()[KEY];
                del.click();
                later(300, function () {
                  r.deleted = !notes()[KEY];
                  r.textCleared = text.value === "";
                  r.tabHasAfterDelete = tab.classList.contains("df-notes-tab--has");
                  done();
                });
              }).catch(function (e) { r.error = String(e && e.stack || e); done(); });
            });
          });
        });
      });
    });
  });
})();
</script>"""

PROBE_LIBRARY = r"""<script>
(function poll(waited) {
  if (!document.querySelector("[data-df-notes] li a") && waited < 15000) return setTimeout(function () { poll(waited + 50); }, 50);
  var r = {
    listed: Array.prototype.map.call(document.querySelectorAll("[data-df-notes] li a"), function (a) { return a.textContent; }),
    tabHidden: !document.querySelector(".df-notes-tab") || document.querySelector(".df-notes-tab").hidden,
    controls: Array.prototype.map.call(document.querySelectorAll("[data-df-notes] button"), function (b) { return b.textContent; }).join("|")
  };
  var pre = document.createElement("pre"); pre.id = "df-test-result";
  pre.textContent = JSON.stringify(r); document.body.appendChild(pre);
})(0);
</script>"""


def run(rel, probe, port, tmp):
    page = SITE / rel
    src = page.read_text("utf-8")
    test = page.with_name("__notes_test__.html")
    test.write_text(src.replace("<head>", "<head>" + SEED, 1).replace("</body>", probe + "</body>", 1), "utf-8")
    try:
        url = f"http://127.0.0.1:{port}/{test.relative_to(SITE).as_posix()}"
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp}/{test.parent.name}",
                              "--window-size=1280,900", "--virtual-time-budget=60000", "--dump-dom", url],
                             capture_output=True, text=True, timeout=180).stdout
    finally:
        test.unlink()
    m = re.search(r'<pre id="df-test-result">(.*?)</pre>', out, re.S)
    return json.loads(html.unescape(m.group(1))) if m else None


def run_page(rel, probe, port, tmp):
    """Headless Chrome on a busy CI runner now and then dumps the page before the probe has
    finished. Retry that case once; a probe that reports a wrong value is never retried."""
    for attempt in (1, 2):
        r = run(rel, probe, port, tmp + f"/try{attempt}")
        if r is not None:
            return r
        print(f"note {rel}: no result from browser on attempt {attempt}")
    return {"error": "no result from browser"}


def check_lesson(r):
    if "error" in r:
        return [r["error"]]
    expected = {
        "tabShown": True, "closedAtStart": True, "opened": True, "focused": True, "saving": "Saving…",
        "words": "2 words", "allCount": 3, "searchCount": 1, "searchTitle": "Core Java",
        "exportApp": "devforge-notes", "exportCount": 3, "imported": 2,
        "afterImport": "Newer Kafka note|Seeded note about the JVM|Imported Redis note",
        "foreign": "That file is not a My Notes export.", "escClosed": True, "uiSaved": False, "tabHas": True,
        "deleteArmed": "Click again to delete", "stillThere": True, "deleted": True, "textCleared": True,
        "tabHasAfterDelete": False,
    }
    errors = [f"{k}: expected {v!r}, got {r.get(k)!r}" for k, v in expected.items() if r.get(k) != v]
    if r.get("pageName") != r.get("h1"):
        errors.append(f"panel names the page {r.get('pageName')!r}, the page title is {r.get('h1')!r}")
    if not r.get("saved") or r["saved"]["text"] != "First thought" or r["saved"]["title"] != r.get("h1") or r["saved"]["course"] != "lld":
        errors.append(f"note not saved under the page key with its title and course: {r.get('saved')!r}")
    if not str(r.get("savedStatus", "")).startswith("Saved "):
        errors.append(f"no saved status: {r.get('savedStatus')!r}")
    want = "First thought\n\n> " + r.get("quoted", "") + "\n\n"
    if r.get("afterQuote") != want or r.get("savedQuote") != want:
        errors.append(f"quote not added and saved: {r.get('afterQuote')!r}")
    if (r.get("navMarks") or 0) < 2:
        errors.append(f"left navigation marks {r.get('navMarks')} pages with notes, expected at least 2")
    if "First thought" in r.get("readerSegments", "") or "My Notes" in r.get("readerSegments", ""):
        errors.append("the page reader would read the notes panel")
    return errors


def check_library(r):
    if "error" in r:
        return [r["error"]]
    errors = []
    if r.get("listed") != ["Kafka", "Core Java"]:
        errors.append(f"library lists {r.get('listed')!r}, expected newest first: Kafka, Core Java")
    if not r.get("tabHidden"):
        errors.append("the My Notes tab shows on the library page, which lists the notes itself")
    if r.get("controls") != "Export JSON|Export Markdown|Import":
        errors.append(f"library export and import controls: {r.get('controls')!r}")
    return errors


def main():
    if not CHROME:
        sys.exit("Chrome or Chromium not found; set CHROME=/path/to/browser")
    if not (SITE / LESSON).exists():
        sys.exit("site/ not built; run mkdocs build first")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for rel, probe, check in ((LESSON, PROBE_LESSON, check_lesson), (LIBRARY, PROBE_LIBRARY, check_library)):
                errors = check(run_page(rel, probe, server.server_address[1], tmp))
                failures += bool(errors)
                print(("FAIL " if errors else "ok   ") + rel)
                for e in errors:
                    print("     " + e)
    finally:
        server.shutdown()
    print(f"notes: {failures} failures")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
