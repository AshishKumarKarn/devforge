#!/usr/bin/env python3
"""Exercise the page reader (docs/assets/js/reader.js) in headless Chrome against the built site.

Headless Chrome has no speech voices, so the test replaces speechSynthesis with a recording
fake that has American, British and Australian voices, a novelty voice and a network voice.
It checks that the bar is mounted, what is read (no diagrams or code, closed answers skipped),
the defaults (English, American accent, a female on-device voice; old saved choices are
replaced), the accent and gender controls, that every sentence is spoken in order with the
chosen speed and volume, that a sentence the engine silently drops is retried and reading
continues, that the block and word highlights and auto-scroll happen, and that the reader
finishes cleanly.

It also reads the second-to-last page of a course to the end and checks that the reader counts
down, opens the next page through instant navigation, reads it from the top, and stops with
"End of <course>" at the end of the section instead of moving on to the next course.

Run after `mkdocs build`:  python tools/check_reader.py
"""
import functools, html, http.server, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
CHROME = os.environ.get("CHROME") or next((c for c in (
    shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if c and pathlib.Path(c).exists()), None)
PAGES = [
    "hld/00-foundations/17-networking-for-designers/04-real-time-communication/index.html",
    "hld/00-foundations/11-transactions/01-isolation-anomalies/index.html",
    "core-java/index.html",
]

MOCK = r"""<script>
(function () {
  var voices = [
    {name: "Albert", lang: "en-US", localService: true, default: true, voiceURI: "albert"},
    {name: "Google US English", lang: "en-US", localService: false, default: false, voiceURI: "g-us"},
    {name: "Aaron", lang: "en-US", localService: true, default: false, voiceURI: "aaron"},
    {name: "Samantha", lang: "en-US", localService: true, default: false, voiceURI: "samantha"},
    {name: "Daniel", lang: "en-GB", localService: true, default: false, voiceURI: "daniel"},
    {name: "Kate", lang: "en-GB", localService: true, default: false, voiceURI: "kate"},
    {name: "Karen", lang: "en-AU", localService: true, default: false, voiceURI: "karen"},
    {name: "Rishi", lang: "en-IN", localService: true, default: false, voiceURI: "rishi"}];
  window.__auto = false;            // false: utterances wait, so the controls can be tested step by step
  var pending = [];
  window.__spoken = []; window.__wordHighlights = 0; window.__maxScroll = 0;
  window.__swallow = 0; window.__swallowed = 0;   // >0: the engine silently drops that many speak() calls
  // record where the reader asks to scroll (smooth scrolling cannot finish in 5 ms sentences)
  var scrollTo = window.scrollTo.bind(window);
  window.scrollTo = function (o) {
    if (o && typeof o.top === "number") window.__maxScroll = Math.max(window.__maxScroll, o.top);
    return scrollTo(o);
  };
  var fake = {
    speaking: false, pending: false, paused: false,
    getVoices: function () { return voices; },
    speak: function (u) {
      if (window.__swallow > 0) { window.__swallow--; window.__swallowed++; return; }   // no start, no end
      window.__spoken.push({text: u.text, lang: u.lang, voice: u.voice && u.voice.name, rate: u.rate, volume: u.volume});
      fake.speaking = true;
      if (u.onstart) u.onstart({});
      if (!window.__auto) return;
      pending.push(setTimeout(function () {
        var first = u.text.search(/\S/);
        if (u.onboundary && first >= 0) {
          var len = (u.text.slice(first).match(/^\S+/) || [""])[0].length;
          u.onboundary({name: "word", charIndex: first, charLength: len});
          if (window.CSS && CSS.highlights && CSS.highlights.has("df-reader-word")) window.__wordHighlights++;
        }
        fake.speaking = false;
        if (u.onend) u.onend({});
      }, 5));
    },
    cancel: function () { pending.forEach(clearTimeout); pending = []; fake.speaking = false; },
    pause: function () {}, resume: function () {},
    addEventListener: function () {}, removeEventListener: function () {}
  };
  Object.defineProperty(window, "speechSynthesis", {value: fake, configurable: true});
  // real utterances only accept real voice objects, so the test uses a plain stand-in
  window.SpeechSynthesisUtterance = function (text) {
    this.text = text; this.lang = ""; this.voice = null; this.rate = 1; this.volume = 1; this.pitch = 1;
  };
  // settings saved by an older version: its voice choices must give way to the new defaults
  localStorage.setItem("df-reader", JSON.stringify({rate: 1.5, volume: 0.4, lang: "hi", gender: "male",
    accents: {en: "en-IN"}, voices: {en: "Rishi"}, autoNext: false}));   // page tests stop at the end
})();
</script>"""

PROBE = r"""<script>
(function () {
  function done(result) {
    var pre = document.createElement("pre"); pre.id = "df-test-result";
    pre.textContent = JSON.stringify(result); document.body.appendChild(pre);
  }
  function last() { return window.__spoken[window.__spoken.length - 1] || {}; }
  setTimeout(function () {
    var article = document.querySelector(".md-content article");
    var bar = article.querySelector(".df-reader");
    if (!bar) return done({error: "reader bar not mounted"});
    var segments = window.dfReader.segments();
    var q = function (a) { return bar.querySelector('[data-reader="' + a + '"]'); };
    var set = function (a, v) { var el = q(a); el.value = v; el.dispatchEvent(new Event("change", {bubbles: true})); };
    var st = function () { return window.dfReader.state(); };
    var steps = window.__steps = {};
    window.scrollTo(0, 0);

    // controls, step by step (utterances do not end on their own yet)
    q("play").click();
    steps.started = st().status;
    steps.firstVoice = last().voice;                       // default: female, American, on-device
    steps.defaults = [q("lang").closest("label").hidden, q("accent").value, q("gender").value,
      Array.prototype.map.call(q("accent").options, function (o) { return o.textContent; }).join("/")].join("|");
    q("play").click();  steps.paused = st().status + "|" + q("play").getAttribute("aria-label");
    var at = st().seg;
    q("play").click();  steps.resumed = st().status + "|" + (st().seg === at);
    q("next").click();  steps.next = st().seg === at + 1;
    window.scrollTo(0, 2000);
    q("restart").click(); steps.restart = st().status + "|" + st().seg;
    set("accent", "en-GB"); steps.british = last().voice;
    set("accent", "en-AU"); steps.australian = last().voice;
    set("accent", "en-GB"); set("gender", "male"); steps.male = last().voice;
    set("accent", "en-US"); set("gender", "female"); steps.female = last().voice;
    q("stop").click();  steps.stopped = st().status + "|" + document.querySelectorAll(".df-reading").length;

    // read from a selected word: pick the 5th word of a paragraph well down the page
    var para = Array.prototype.filter.call(article.querySelectorAll("p"), function (x) {
      return x.closest(".df-reader") === null && x.firstChild && x.firstChild.nodeType === 3 &&
        x.firstChild.nodeValue.split(/\s+/).length > 8 && x.getBoundingClientRect().top > 1500;
    })[0];
    var tn = para.firstChild, words = tn.nodeValue.split(/(\s+)/);
    var wi = 8;
    while (words[wi] && words[wi].length < 4) wi += 2;        // even indexes are words, odd are spaces
    var word = words[wi], at = words.slice(0, wi).join("").length;
    var range = document.createRange();
    range.setStart(tn, at + 2); range.setEnd(tn, at + 3);    // inside the word: reading starts at its beginning
    window.getSelection().removeAllRanges(); window.getSelection().addRange(range);
    window.__spoken.length = 0;
    setTimeout(function () {
      var here = document.querySelector(".df-reader-here");
      steps.hereShown = !!here && !here.hidden;
      if (here) here.click();
      steps.hereWord = (last().text || "").split(/\s+/)[0] === word.replace(/^\s+/, "");
      steps.hereBlock = document.querySelector(".df-reading") === para;
      steps.hereStatus = st().status;
      q("stop").click();
      layoutTests(fullRead);
    }, 600);
  }, 300);

  function layoutTests(next) {
    var bar = document.querySelector(".df-reader");
    var steps = window.__steps;
    var q = function (a) { return bar.querySelector('[data-reader="' + a + '"]'); };
    var panel = bar.querySelector(".df-reader__panel");
    var article = document.querySelector(".md-content article");
    function ptr(el, type, x, y, kind) {
      el.dispatchEvent(new PointerEvent(type, {bubbles: true, cancelable: true, pointerId: kind === "touch" ? 2 : 1,
        pointerType: kind, button: 0, buttons: type === "pointerup" ? 0 : 1, clientX: x, clientY: y, isPrimary: true}));
    }
    // collapse and expand the settings row
    var before = panel.hidden;
    q("toggle").click();
    var after = panel.hidden;
    q("toggle").click();
    steps.collapse = (before !== after) && panel.hidden === before;
    // drag the bar out by its grip, then dock it again
    var g = q("grip").getBoundingClientRect(), b0 = bar.getBoundingClientRect();
    ptr(q("grip"), "pointerdown", g.left + 5, g.top + 5, "mouse");
    ptr(q("grip"), "pointermove", g.left + 205, g.top + 305, "mouse");
    ptr(q("grip"), "pointerup", g.left + 205, g.top + 305, "mouse");
    var r = bar.getBoundingClientRect();
    steps.floated = bar.classList.contains("df-reader--floating") && bar.parentElement === document.body &&
      getComputedStyle(bar).position === "fixed" && Math.abs(r.top - (b0.top + 300)) < 6;
    q("dock").click();
    steps.docked = !bar.classList.contains("df-reader--floating") && article.firstElementChild === bar;
    // minimize; the round button uses the accent colour
    q("minimize").click();
    var fab = document.querySelector(".df-reader-fab");
    steps.minimized = bar.hidden && !!fab && !fab.hidden &&
      getComputedStyle(fab).backgroundColor !== getComputedStyle(document.body).backgroundColor;
    // mouse: press and drag moves it and does not open the reader
    var f = fab.getBoundingClientRect();
    ptr(fab, "pointerdown", f.left + 10, f.top + 10, "mouse");
    ptr(fab, "pointermove", f.left - 290, f.top - 190, "mouse");
    ptr(fab, "pointerup", f.left - 290, f.top - 190, "mouse");
    fab.click();                                    // the browser's click after a drag
    var m = fab.getBoundingClientRect();
    steps.fabMouseDrag = Math.abs(m.left - (f.left - 300)) < 6 && bar.hidden;
    // touch: a quick swipe does not move it; hold, then drag, moves it
    ptr(fab, "pointerdown", m.left + 10, m.top + 10, "touch");
    ptr(fab, "pointermove", m.left + 10, m.top + 110, "touch");
    ptr(fab, "pointerup", m.left + 10, m.top + 110, "touch");
    fab.click();
    steps.fabSwipe = Math.abs(fab.getBoundingClientRect().top - m.top) < 2 && bar.hidden;
    ptr(fab, "pointerdown", m.left + 10, m.top + 10, "touch");
    setTimeout(function () {
      ptr(fab, "pointermove", m.left + 10, m.top - 90, "touch");
      ptr(fab, "pointerup", m.left + 10, m.top - 90, "touch");
      fab.click();
      steps.fabTouchDrag = Math.abs(fab.getBoundingClientRect().top - (m.top - 100)) < 6 && bar.hidden;
      // a single tap opens the reader
      var t = fab.getBoundingClientRect();
      ptr(fab, "pointerdown", t.left + 10, t.top + 10, "touch");
      ptr(fab, "pointerup", t.left + 10, t.top + 10, "touch");
      fab.click();
      steps.fabTap = !bar.hidden && fab.hidden;
      next();
    }, 500);
  }

  function fullRead() {
    var bar = document.querySelector(".df-reader");
    var q = function (a) { return bar.querySelector('[data-reader="' + a + '"]'); };
    var segments = window.dfReader.segments();
    var steps = window.__steps;
    // full read from the top with the female voice
    window.__spoken.length = 0; window.__auto = true;
    window.__swallow = 1;                                  // the engine drops the first sentence: must recover
    window.scrollTo(0, 0);
    q("restart").click();
    var started = Date.now();
    (function wait() {
      var status = bar.querySelector(".df-reader__status").textContent;
      if (status === "Finished" || Date.now() - started > 120000) {
        done({
          status: status, segments: segments, spoken: window.__spoken, steps: steps,
          highlightedLeft: document.querySelectorAll(".df-reading").length,
          wordHighlights: window.__wordHighlights, maxScroll: window.__maxScroll,
          voiceOptions: q("voice").querySelectorAll("option").length,
          voiceNames: Array.prototype.map.call(q("voice").options, function (o) { return o.textContent; }),
          swallowed: window.__swallowed,
          panelOpen: !bar.hidden && !!bar.querySelector(".df-reader__panel")
        });
      } else setTimeout(wait, 50);
    })();
  }
})();
</script>"""


# Reads a page, follows the countdown to the next page of the section, reads that one, and stops.
PROBE_NEXT = r"""<script>
(function () {
  var log = {statuses: [], pages: [], playingOnArrival: null};
  function status() { var el = document.querySelector(".df-reader__status"); return el ? el.textContent : ""; }
  function done() {                       // kept up to date: instant navigation replaces the page body
    var pre = document.getElementById("df-test-result");
    if (!pre) { pre = document.createElement("pre"); pre.id = "df-test-result"; document.body.appendChild(pre); }
    pre.textContent = JSON.stringify(log);
  }
  setTimeout(function () {
    log.section = window.dfReader.section();
    log.next = window.dfReader.next();
    log.pages.push(location.pathname);
    window.__auto = true;
    document.querySelector('.df-reader [data-reader="restart"]').click();
    var started = Date.now(), arrived = false;
    (function wait() {
      var s = status();
      if (s && log.statuses[log.statuses.length - 1] !== s && !/^\d+ \/ \d+$/.test(s)) log.statuses.push(s);
      var swapped = window.dfReader.next(), old = log.next && log.next.href;   // the new page's footer is in
      if (!arrived && location.pathname !== log.pages[0] && window.dfReader.state() &&
          (!swapped || swapped.href !== old) && window.dfReader.state().status !== "idle") {
        arrived = true;
        log.pages.push(location.pathname);
        log.playingOnArrival = window.dfReader.state().status;
        log.nextOnLast = window.dfReader.next();
      }
      done();
      if ((arrived && /^Finished/.test(s)) || Date.now() - started > 240000) return;
      setTimeout(wait, 50);
    })();
  }, 300);
})();
</script>"""


def section_end_pair():
    """The last two pages of a course: (second-to-last, last, course title), from the built footers."""
    def footer_next(page):
        m = re.search(r'<a href="([^"]*)" class="md-footer__link md-footer__link--next"', page.read_text("utf-8"))
        return (page.parent / m.group(1)).resolve() / "index.html" if m else None
    course = "lld"
    page = SITE / course / "index.html"
    trail = [page]
    while True:
        nxt = footer_next(trail[-1])
        if not nxt or course not in nxt.relative_to(SITE.resolve()).parts[:1]:
            break
        trail.append(nxt)
    return trail[-2].resolve().relative_to(SITE.resolve()), trail[-1].resolve().relative_to(SITE.resolve())


def run_continue(port, tmp):
    """Runs PROBE_NEXT on the page itself (not a copy), so it is found in the navigation."""
    rel, last = section_end_pair()
    page = SITE / rel
    src = page.read_text("utf-8")
    mock = MOCK.replace("autoNext: false", "autoNext: true")
    # instant navigation only follows links listed in the sitemap, which names the build's site_url
    sitemap = SITE / "sitemap.xml"
    sitemap_src = sitemap.read_text("utf-8")
    site_url = re.search(r"<loc>(https?://[^/]+/(?:[^<]*?/)?)</loc>", sitemap_src).group(1)
    sitemap.write_text(sitemap_src.replace(site_url, f"http://127.0.0.1:{port}/"), "utf-8")
    page.write_text(src.replace("<head>", "<head>" + mock, 1).replace("</body>", PROBE_NEXT + "</body>", 1), "utf-8")
    try:
        url = f"http://127.0.0.1:{port}/{rel.as_posix()}"
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp}/n",
                              "--window-size=1280,900", "--virtual-time-budget=600000", "--dump-dom", url],
                             capture_output=True, text=True, timeout=400).stdout
    finally:
        page.write_text(src, "utf-8")
        sitemap.write_text(sitemap_src, "utf-8")
    m = re.search(r'<pre id="df-test-result">(.*?)</pre>', out, re.S)
    r = json.loads(html.unescape(m.group(1))) if m else {"error": "no result from browser"}
    errors = []
    if "error" in r:
        return rel, last, [r["error"]]
    if r.get("section") != "Low-Level Design":
        errors.append(f"section not found in the navigation: {r.get('section')!r}")
    if not r.get("next") or not r["next"]["href"].rstrip("/").endswith(last.parent.as_posix()):
        errors.append(f"next page in the section not found: {r.get('next')!r}")
    if not any(s.startswith("Next: ") and s.endswith(" in 3 s") for s in r.get("statuses", [])):
        errors.append(f"no countdown before moving on: {r.get('statuses')}")
    if len(r.get("pages", [])) != 2 or not r["pages"][1].rstrip("/").endswith(last.parent.as_posix()):
        errors.append(f"did not open the next page: {r.get('pages')}")
    if r.get("playingOnArrival") != "playing":
        errors.append(f"reading did not continue on the next page: {r.get('playingOnArrival')!r}")
    if r.get("nextOnLast") is not None:
        errors.append(f"the last page of the section offers to move on to {r.get('nextOnLast')!r}")
    if not r.get("statuses") or r["statuses"][-1] != "Finished. End of Low-Level Design":
        errors.append(f"did not stop at the end of the section: {r.get('statuses')}")
    return rel, last, errors


def run_page(rel, port, tmp):
    page = SITE / rel
    src = page.read_text("utf-8")
    test = page.with_name("__reader_test__.html")
    test.write_text(src.replace("<head>", "<head>" + MOCK, 1).replace("</body>", PROBE + "</body>", 1), "utf-8")
    try:
        url = f"http://127.0.0.1:{port}/{test.relative_to(SITE).as_posix()}"
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp}/p",
                              "--window-size=1280,900", "--virtual-time-budget=300000", "--dump-dom", url],
                             capture_output=True, text=True, timeout=300).stdout
    finally:
        test.unlink()
    m = re.search(r'<pre id="df-test-result">(.*?)</pre>', out, re.S)
    return json.loads(html.unescape(m.group(1))) if m else {"error": "no result from browser"}


def check(rel, r):
    errors = []
    if "error" in r:
        return [r["error"]]
    joined = " ".join(r["segments"])
    for banned in ("sequenceDiagram", "participant ", "import java", "public class", "flowchart"):
        if banned in joined:
            errors.append(f"diagram or code text was read: {banned!r}")
    if not r["segments"]:
        errors.append("nothing to read")
    spoken = r["spoken"]
    if r["status"] != "Finished":
        errors.append(f"did not finish, status {r['status']!r}")
    if not spoken:
        errors.append("nothing was spoken")
    if any(abs(s["rate"] - 1.5) > 1e-6 or abs(s["volume"] - 0.4) > 1e-6 for s in spoken):
        errors.append("saved speed or volume not applied")
    text = "".join(s["text"] for s in spoken)
    if re.sub(r"\s+", "", text) != re.sub(r"\s+", "", "".join(r["segments"])):
        errors.append("spoken text does not match the readable text in order")
    if any(s["voice"] != "Samantha" or s["lang"] != "en-US" for s in spoken):
        errors.append("text was not spoken with the female American on-device voice")
    if r.get("swallowed") != 1:
        errors.append("the dropped-sentence test did not run")
    if any("Albert" in n for n in r.get("voiceNames", [])):
        errors.append("a novelty voice was offered")
    expected = {"started": "playing", "firstVoice": "Samantha", "defaults": "true|en-US|female|American/British/Australian",
                "paused": "paused|Resume", "resumed": "playing|true",
                "next": True, "restart": "playing|0", "british": "Kate", "australian": "Karen", "male": "Daniel",
                "female": "Samantha", "stopped": "idle|0",
                "hereShown": True, "hereWord": True, "hereBlock": True, "hereStatus": "playing",
                "collapse": True, "floated": True, "docked": True, "minimized": True,
                "fabMouseDrag": True, "fabSwipe": True, "fabTouchDrag": True, "fabTap": True}
    for k, v in expected.items():
        got = r["steps"].get(k)
        if str(got) != str(v):
            errors.append(f"control step {k}: expected {v!r}, got {got!r}")
    diagrams = [s for s in r["segments"] if s.startswith("Diagram.")]
    if "df-mermaid" in (SITE / rel).read_text("utf-8") and not diagrams:
        errors.append("diagrams were not narrated")
    if any(s == "Diagram." or not s.endswith("End of diagram.") for s in diagrams):
        errors.append("a diagram has an empty or truncated narration")
    if r["highlightedLeft"]:
        errors.append("block highlight left behind after finishing")
    specials = [" ".join(s.split()) for s in r["segments"] if s.startswith(("Diagram.", "Image.", "Code example"))]
    on_screen = [s for s in spoken if not any(" ".join(s["text"].split()) in x for x in specials)]
    if r["wordHighlights"] < len(on_screen) * 0.9:
        errors.append(f"word highlight set for only {r['wordHighlights']} of {len(on_screen)} on-screen sentences")
    if r["maxScroll"] <= 0:
        errors.append("page did not scroll while reading")
    if r["voiceOptions"] < 1 or not r["panelOpen"]:
        errors.append("controls not rendered")
    return errors


def main():
    if not CHROME:
        sys.exit("Chrome or Chromium not found; set CHROME=/path/to/browser")
    if not (SITE / PAGES[0]).exists():
        sys.exit("site/ not built; run mkdocs build first")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for rel in PAGES:
                r = run_page(rel, server.server_address[1], tmp)
                errors = check(rel, r)
                failures += bool(errors)
                n = len(r.get("spoken", []))
                print(("FAIL " if errors else "ok   ") + f"{rel}: {len(r.get('segments', []))} blocks, {n} sentences spoken")
                for e in errors:
                    print("     " + e)
            rel, last, errors = run_continue(server.server_address[1], tmp)
            failures += bool(errors)
            print(("FAIL " if errors else "ok   ") + f"continue: {rel.parent} -> {last.parent}, stops at the end of the course")
            for e in errors:
                print("     " + e)
    finally:
        server.shutdown()
    print(f"{len(PAGES) + 1} checks, {failures} failures")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
