/*
 * DevForge page reader: reads the open page aloud with the browser's Web Speech API.
 *
 * What it reads
 *   Headings, paragraphs, list items, table rows, admonitions and the titles of closed
 *   question blocks. Diagrams are not skipped: each one is spoken from the narration the
 *   build adds (data-df-narration, generated from the Mermaid source by hooks/narrate.py,
 *   or written by hand). Images are spoken from data/narrations.yml or their alt text.
 *   Code examples are announced by file name and skipped.
 *
 * Controls
 *   Play, pause and resume, restart from the top, stop, previous and next block, speed,
 *   volume, language, accent, female or male voice, a specific voice, and auto-scroll.
 *   Select any text on the page (double-click a word, or long-press on a phone) and a
 *   "Read from here" button starts reading at that word.
 *   The block being read is highlighted (and the word, where the voice reports word
 *   boundaries), and the page scrolls to follow it. Settings persist in localStorage.
 *
 * Configuration (mkdocs.yml, extra.reader)
 *   languages: code, label, accents [{code, label}], optional script (a regex, so text in
 *              that script is spoken with that language's voice automatically).
 *   voice_genders: {female: [names], male: [names]}. Browsers do not report a voice's
 *              gender, so it is inferred from the voice name.
 *   Adding a language, accent or dialect is a config entry, not a code change.
 *
 * Self-contained, no dependencies; works with Material for MkDocs instant navigation.
 * Add the class "df-reader-skip" to any element the reader should ignore.
 */
(function () {
  "use strict";

  if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) return;

  var synth = window.speechSynthesis;
  var STORE = "df-reader";
  var BLOCKS = "h1,h2,h3,h4,h5,h6,p,li,tr,dt,dd,summary,.admonition-title,figcaption";
  var SPECIAL = ".df-mermaid,img,div.highlight";
  var SKIP = [
    ".df-reader", ".df-reader-skip", ".df-mermaid", "svg", "img", "picture", "video",
    "pre", ".highlight", ".highlighttable", ".headerlink", ".df-meta", ".md-source-file",
    ".md-content__button", ".tabbed-labels", "script", "style", "noscript", ".footnote-backref",
    "button", "input", "select", "textarea"
  ].join(",");
  var ICONS = {
    play: "M8,5.14V19.14L19,12.14L8,5.14Z",
    pause: "M14,19H18V5H14M6,19H10V5H6V19Z",
    stop: "M18,18H6V6H18V18Z",
    restart: "M12,5V1L7,6L12,11V7A6,6 0 0,1 18,13A6,6 0 0,1 12,19A6,6 0 0,1 6,13H4A8,8 0 0,0 12,21A8,8 0 0,0 20,13A8,8 0 0,0 12,5Z",
    prev: "M6,18V6H8V18H6M9.5,12L18,6V18L9.5,12Z",
    next: "M16,18H18V6H16M6,18L14.5,12L6,6V18Z",
    volume: "M14,3.23V5.29C16.89,6.15 19,8.83 19,12C19,15.17 16.89,17.84 14,18.7V20.77C18,19.86 21,16.28 21,12C21,7.72 18,4.14 14,3.23M16.5,12C16.5,10.23 15.5,8.71 14,7.97V16C15.5,15.29 16.5,13.76 16.5,12M3,9V15H7L12,20V4L7,9H3Z",
    here: "M8,5.14V19.14L19,12.14L8,5.14Z",
    listen: "M12,1C7,1 3,5 3,10V17A3,3 0 0,0 6,20H9V12H5V10A7,7 0 0,1 12,3A7,7 0 0,1 19,10V12H15V20H18A3,3 0 0,0 21,17V10C21,5 16.97,1 12,1Z"
  };
  var SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
  var GENDERS = [["any", "Any voice"], ["female", "Female"], ["male", "Male"]];

  /* ---------- configuration ---------- */

  var DEFAULTS = {
    languages: [
      { code: "en", label: "English", accents: [{ code: "en-IN", label: "Indian" }, { code: "en-GB", label: "British" }, { code: "en-US", label: "American" }] },
      { code: "hi", label: "हिन्दी (Hindi)", accents: [{ code: "hi-IN", label: "India" }], script: "[\\u0900-\\u097F]" }
    ],
    voice_genders: { female: ["female"], male: ["male"] }
  };

  function readConfig() {
    var el = document.getElementById("df-reader-config");
    var cfg = null;
    try { cfg = el ? JSON.parse(el.textContent) : null; } catch (e) { cfg = null; }
    if (!cfg || !cfg.languages || !cfg.languages.length) cfg = DEFAULTS;
    cfg.voice_genders = cfg.voice_genders || DEFAULTS.voice_genders;
    cfg.languages.forEach(function (l) {
      l.scriptRe = l.script ? new RegExp(l.script) : null;
      if (!l.accents || !l.accents.length) {                  // older config: voice_langs only
        l.accents = (l.voice_langs || [l.code]).map(function (c) { return { code: c, label: c }; });
      }
    });
    return cfg;
  }

  var config = readConfig();

  function loadSettings() {
    var s = {};
    try { s = JSON.parse(localStorage.getItem(STORE)) || {}; } catch (e) { /* private mode */ }
    return {
      rate: SPEEDS.indexOf(s.rate) >= 0 ? s.rate : 1,
      volume: typeof s.volume === "number" ? Math.min(1, Math.max(0, s.volume)) : 1,
      lang: config.languages.some(function (l) { return l.code === s.lang; }) ? s.lang : config.languages[0].code,
      accents: s.accents || {},        // chosen accent per language: {en: "en-GB"}
      gender: ["any", "female", "male"].indexOf(s.gender) >= 0 ? s.gender : "any",
      voices: s.voices || {},          // chosen voice name per language
      follow: s.follow !== false
    };
  }

  var settings = loadSettings();

  function saveSettings() {
    try { localStorage.setItem(STORE, JSON.stringify(settings)); } catch (e) { /* ignore */ }
  }

  /* ---------- voices ---------- */

  function language(code) {
    return config.languages.filter(function (l) { return l.code === code; })[0] || config.languages[0];
  }

  function accentOf(lang) {
    var chosen = settings.accents[lang.code];
    return lang.accents.filter(function (a) { return a.code === chosen; })[0] || lang.accents[0];
  }

  var genderCache = {};
  function genderOf(voice) {
    if (voice.name in genderCache) return genderCache[voice.name];
    var name = " " + voice.name.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ") + " ";
    var found = null;
    ["female", "male"].forEach(function (g) {                 // female first: "female" contains "male"
      if (found) return;
      (config.voice_genders[g] || []).concat([g]).forEach(function (n) {
        var key = " " + String(n).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim() + " ";
        if (!found && name.indexOf(key) >= 0) found = g;
      });
    });
    genderCache[voice.name] = found;
    return found;
  }

  function matchesLang(voice, code) {
    var vl = (voice.lang || "").replace("_", "-").toLowerCase();
    var c = code.toLowerCase();
    return vl === c || vl.indexOf(c + "-") === 0 || (c.indexOf("-") < 0 && vl.split("-")[0] === c);
  }

  function byLocalFirst(a, b) {                               // local voices report word boundaries
    return (b.localService ? 1 : 0) - (a.localService ? 1 : 0);
  }

  /** Voices for a language, best match first, and a note when a preference could not be met. */
  function candidates(lang) {
    var all = synth.getVoices();
    var accent = accentOf(lang);
    var inLang = all.filter(function (v) { return lang.accents.some(function (a) { return matchesLang(v, a.code); }); });
    var inAccent = inLang.filter(function (v) { return matchesLang(v, accent.code); });
    var note = "";
    var pool = inAccent;
    if (!pool.length && inLang.length) {
      pool = inLang;
      note = "No " + accent.label + " " + lang.label + " voice on this device, using another accent";
    }
    if (settings.gender !== "any" && pool.length) {
      var gendered = pool.filter(function (v) { return genderOf(v) === settings.gender; });
      if (gendered.length) pool = gendered;
      else note = "No " + settings.gender + " " + lang.label + " voice on this device";
    }
    if (!inLang.length && all.length) note = "No " + lang.label + " voice on this device; install one in your system's speech settings";
    return { list: pool.slice().sort(byLocalFirst), note: note };
  }

  function voiceFor(lang) {
    var list = candidates(lang).list;
    var preferred = settings.voices[lang.code];
    return list.filter(function (v) { return v.name === preferred; })[0] || list[0] || null;
  }

  /* ---------- extracting the readable text ---------- */

  function isSkipped(el, root) {
    for (var n = el; n && n !== root; n = n.parentElement) {
      if (n.matches && n.matches(SKIP)) return true;
      if (n.hidden || n.getAttribute("aria-hidden") === "true") return true;
    }
    return false;
  }

  function insideClosedDetails(el) {
    var d = el.closest("details:not([open])");
    if (!d) return false;
    var summary = el.closest("summary");                      // a closed <details> shows only its summary
    return !(summary && summary.parentElement === d);
  }

  /** Text of a block without its nested blocks, plus a map from text offsets to DOM text nodes. */
  function blockText(block) {
    var text = "";
    var map = [];
    var isRow = block.tagName === "TR";
    (function walk(node) {
      for (var c = node.firstChild; c; c = c.nextSibling) {
        if (c.nodeType === 3) {
          var value = c.nodeValue;
          if (value) {
            map.push({ node: c, start: text.length, end: text.length + value.length });
            text += value;
          }
        } else if (c.nodeType === 1) {
          if (c.matches(SKIP)) continue;
          if (!isRow && c.matches(BLOCKS)) continue;           // read separately
          if (c.tagName === "BR") { text += " "; continue; }
          var before = text.length;
          walk(c);
          if (isRow && (c.tagName === "TD" || c.tagName === "TH") && text.length > before) text += ". ";
          else if (/^(DIV|UL|OL|TABLE|DETAILS|BLOCKQUOTE)$/.test(c.tagName)) text += " ";
        }
      }
    })(block);
    return { text: text, map: map };
  }

  /** What to say for a diagram, an image or a code block; "" means skip it silently. */
  function specialText(el) {
    if (el.classList.contains("df-mermaid")) {
      var n = el.getAttribute("data-df-narration");
      return n ? "Diagram. " + n + " End of diagram." : "";
    }
    if (el.tagName === "IMG") {
      var described = el.getAttribute("data-df-narration") || el.getAttribute("alt") || "";
      return described.trim() ? "Image. " + described.trim() : "";
    }
    if (el.matches("div.highlight")) {
      var title = el.querySelector(".filename");
      var name = title ? title.textContent.trim() : "";
      if (!name || /^output$/i.test(name)) return "";
      return "Code example, " + name.replace(/\.java$/, " dot java") + ", skipped.";
    }
    return "";
  }

  /** Splits text into sentence-sized chunks; Chrome stops long utterances, and short ones restart quickly. */
  function chunks(text) {
    var bounds = [];
    var re = /[.!?।]+(?=\s+\S)/g;                             // end punctuation followed by more text
    var m;
    while ((m = re.exec(text))) {
      var next = text.slice(re.lastIndex).match(/^\s+(\S)/);
      if (next && /[a-z]/.test(next[1])) continue;            // "e.g. the", "vs. a": not a sentence end
      bounds.push(re.lastIndex);
    }
    bounds.push(text.length);
    var out = [];
    var start = 0;
    bounds.forEach(function (end) {
      while (end - start > 240) {                              // very long sentence: split at a comma or space
        var cut = text.lastIndexOf(", ", start + 240);
        if (cut <= start + 40) cut = text.lastIndexOf(" ", start + 240);
        if (cut <= start + 40) cut = start + 239;
        out.push({ start: start, end: cut + 1 });
        start = cut + 1;
      }
      if (/\S/.test(text.slice(start, end))) out.push({ start: start, end: end });
      start = end;
    });
    return out;
  }

  function collectSegments(root) {
    var segments = [];
    var nodes = root.querySelectorAll(BLOCKS + "," + SPECIAL);
    for (var i = 0; i < nodes.length; i++) {
      var b = nodes[i];
      var t;
      if (b.matches(SPECIAL)) {
        if (isSkipped(b.parentElement, root) || insideClosedDetails(b)) continue;
        if (b.tagName === "IMG" && b.closest(".df-mermaid")) continue;
        var said = specialText(b);
        if (!said) continue;
        t = { text: said, map: [] };                          // no word highlight: there are no words on screen
      } else {
        if (isSkipped(b, root) || insideClosedDetails(b)) continue;
        if (b.closest("tr") && b.tagName !== "TR") continue;  // cells are read as part of their row
        t = blockText(b);
        if (!/[\p{L}\p{N}]/u.test(t.text)) continue;
      }
      var parts = chunks(t.text);
      if (parts.length) segments.push({ el: b, text: t.text, map: t.map, chunks: parts });
    }
    return segments;
  }

  /* ---------- highlighting and scrolling ---------- */

  var hasHighlights = typeof CSS !== "undefined" && CSS.highlights && typeof Highlight !== "undefined";

  function clearWord() {
    if (hasHighlights) CSS.highlights.delete("df-reader-word");
  }

  function highlightWord(segment, from, length) {
    if (!hasHighlights || !segment.map.length) return;
    var to = from + Math.max(1, length);
    var range = document.createRange();
    var started = false;
    for (var i = 0; i < segment.map.length; i++) {
      var m = segment.map[i];
      if (!started && from < m.end) {
        range.setStart(m.node, Math.max(0, from - m.start));
        started = true;
      }
      if (started && to <= m.end) {
        range.setEnd(m.node, Math.max(0, to - m.start));
        CSS.highlights.set("df-reader-word", new Highlight(range));
        followRect(range.getBoundingClientRect());
        return;
      }
    }
  }

  function followRect(rect) {
    if (!settings.follow || !rect || (!rect.width && !rect.height)) return;
    var top = 110, bottom = window.innerHeight - 90;
    if (rect.top < top || rect.bottom > bottom) {
      var y = window.scrollY + rect.top - window.innerHeight * 0.35;
      window.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
    }
  }

  /* ---------- player ---------- */

  var state = null;   // per page: { root, bar, segments, seg, chunk, status: idle|playing|paused, token, utterance }

  function setStatus(text) {
    if (state && state.statusEl) state.statusEl.textContent = text;
  }

  function progress() {
    return (state.seg + 1) + " / " + state.segments.length;
  }

  function markBlock() {
    document.querySelectorAll(".df-reading").forEach(function (e) { e.classList.remove("df-reading"); });
    clearWord();
    var s = state.segments[state.seg];
    if (!s) return;
    s.el.classList.add("df-reading");
    var r = s.el.getBoundingClientRect();
    // tall blocks (diagrams, long paragraphs): bring their top into view
    followRect({ top: r.top, bottom: Math.min(r.bottom, r.top + 120), width: r.width, height: r.height });
    setStatus(progress());
  }

  function languageForChunk(text) {
    var selected = language(settings.lang);
    for (var i = 0; i < config.languages.length; i++) {      // text in another configured script uses that voice
      var l = config.languages[i];
      if (l !== selected && l.scriptRe && l.scriptRe.test(text)) return l;
    }
    return selected;
  }

  function speakCurrent() {
    var s = state.segments[state.seg];
    if (!s) { stop(true); return; }
    var c = s.chunks[state.chunk];
    var from = c.start;
    if (state.startAt != null && state.startAt > c.start && state.startAt < c.end) from = state.startAt;
    state.startAt = null;
    state.chunkFrom = from;                                    // a restart (speed, voice, resume) begins here again
    var text = s.text.slice(from, c.end);
    var token = ++state.token;
    var lang = languageForChunk(text);
    var u = new SpeechSynthesisUtterance(text);
    var v = voiceFor(lang);
    if (v) u.voice = v;
    u.lang = v ? v.lang : accentOf(lang).code;
    u.rate = settings.rate;
    u.volume = settings.volume;
    u.onboundary = function (e) {
      if (token !== state.token || e.name === "sentence") return;
      var len = e.charLength || ((text.slice(e.charIndex).match(/^\S+/) || [""])[0].length);
      highlightWord(s, from + e.charIndex, len);
    };
    u.onend = function () {
      if (token !== state.token || state.status !== "playing") return;
      advance();
    };
    u.onerror = function (e) {
      if (token !== state.token) return;
      if (e.error === "interrupted" || e.error === "canceled") return;
      advance();                                               // skip what cannot be spoken
    };
    state.utterance = u;                                       // keep a reference: Chrome may drop events otherwise
    synth.speak(u);
  }

  function advance() {
    var s = state.segments[state.seg];
    if (s && state.chunk + 1 < s.chunks.length) {
      state.chunk++;
    } else {
      state.seg++;
      state.chunk = 0;
      if (state.seg >= state.segments.length) { stop(true); return; }
      markBlock();
    }
    speakCurrent();
  }

  function restartChunk() {
    if (!state || state.status !== "playing") return;
    state.startAt = state.chunkFrom;
    state.token++;
    synth.cancel();
    speakCurrent();
  }

  function firstVisibleSegment() {
    for (var i = 0; i < state.segments.length; i++) {
      if (state.segments[i].el.getBoundingClientRect().bottom > 80) return i;
    }
    return 0;
  }

  /** Play from where the reader is looking, or resume after a pause. */
  function play(fromTop) {
    if (state.status === "idle") {
      state.segments = collectSegments(state.root);
      if (!state.segments.length) { setStatus("Nothing to read on this page"); return; }
      state.seg = fromTop ? 0 : firstVisibleSegment();
      state.chunk = 0;
    }
    state.status = "playing";
    updateButtons();
    synth.cancel();
    markBlock();
    var note = candidates(language(settings.lang)).note;
    if (note) setStatus(note);
    speakCurrent();
  }

  function pause() {
    state.status = "paused";
    state.startAt = state.chunkFrom;
    state.token++;
    synth.cancel();                                            // resume restarts the current sentence
    clearWord();
    updateButtons();
    setStatus("Paused at " + progress());
  }

  function restart() {
    stop();
    play(true);
  }

  function stop(finished) {
    if (!state) return;
    state.status = "idle";
    state.startAt = null;
    state.token++;
    synth.cancel();
    clearWord();
    document.querySelectorAll(".df-reading").forEach(function (e) { e.classList.remove("df-reading"); });
    updateButtons();
    setStatus(finished === true ? "Finished" : "");
  }

  function jump(step) {
    if (state.status === "idle") return;
    state.startAt = null;
    state.seg = Math.min(state.segments.length - 1, Math.max(0, state.seg + step));
    state.chunk = 0;
    state.token++;
    synth.cancel();
    markBlock();
    if (state.status === "playing") speakCurrent();
  }

  /* ---------- read from a selected word ---------- */

  var hereBtn = null;

  function firstTextNode(node, offset) {
    if (node.nodeType === 3) return { node: node, offset: offset };
    var start = node.childNodes[offset] || node;
    var walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    walker.currentNode = start;
    var t = start.nodeType === 3 ? start : walker.nextNode();
    return t ? { node: t, offset: 0 } : null;
  }

  /** Where a selection starts, as a segment index and a text offset (at the start of the word). */
  function locate(range, segments) {
    var at = firstTextNode(range.startContainer, range.startOffset);
    if (!at) return null;
    for (var i = 0; i < segments.length; i++) {
      var s = segments[i];
      for (var j = 0; j < s.map.length; j++) {
        if (s.map[j].node === at.node) {
          var offset = s.map[j].start + Math.min(at.offset, s.map[j].end - s.map[j].start);
          while (offset > 0 && /[\p{L}\p{N}'’_-]/u.test(s.text.charAt(offset - 1))) offset--;
          return { seg: i, offset: offset };
        }
      }
    }
    for (var k = 0; k < segments.length; k++) {               // a diagram or a block without a word map
      if (segments[k].el.contains(at.node)) return { seg: k, offset: 0 };
    }
    return null;
  }

  function hideHere() {
    if (hereBtn) hereBtn.hidden = true;
  }

  function showHere() {
    if (!state) return hideHere();
    var sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount || !/\S/.test(sel.toString())) return hideHere();
    var range = sel.getRangeAt(0);
    var node = range.startContainer.nodeType === 3 ? range.startContainer.parentElement : range.startContainer;
    if (!node || !state.root.contains(node) || node.closest(".df-reader")) return hideHere();
    if (!hereBtn) {
      hereBtn = document.createElement("button");
      hereBtn.type = "button";
      hereBtn.className = "df-reader-here";
      hereBtn.innerHTML = icon("here") + "<span>Read from here</span>";
      hereBtn.addEventListener("mousedown", function (e) { e.preventDefault(); });   // keep the selection
      hereBtn.addEventListener("click", function () { playFromSelection(); });
      document.body.appendChild(hereBtn);
    }
    var rects = range.getClientRects();
    var r = rects.length ? rects[0] : range.getBoundingClientRect();
    hereBtn.hidden = false;
    var below = r.top < 150 || window.matchMedia("(pointer: coarse)").matches;      // phones show their own menu above
    var top = below ? r.bottom + 8 : r.top - hereBtn.offsetHeight - 8;
    var left = Math.min(Math.max(8, r.left), document.documentElement.clientWidth - hereBtn.offsetWidth - 8);
    hereBtn.style.top = (top + window.scrollY) + "px";
    hereBtn.style.left = (left + window.scrollX) + "px";
  }

  function playFromSelection() {
    var sel = window.getSelection();
    if (!state || !sel || !sel.rangeCount) return;
    var range = sel.getRangeAt(0);
    var segments = state.status === "idle" ? collectSegments(state.root) : state.segments;
    var spot = locate(range, segments);
    hideHere();
    if (!spot) { setStatus("That part of the page is not read aloud"); return; }
    sel.removeAllRanges();
    state.token++;
    synth.cancel();
    state.segments = segments;
    state.seg = spot.seg;
    var chunksOf = segments[spot.seg].chunks;
    state.chunk = 0;
    for (var i = 0; i < chunksOf.length; i++) if (chunksOf[i].start <= spot.offset) state.chunk = i;
    state.startAt = spot.offset;
    openPanel();
    state.status = "paused";                                   // play() resumes from the spot set above
    play(false);
  }

  var selectionTimer = 0;
  document.addEventListener("selectionchange", function () {
    clearTimeout(selectionTimer);
    selectionTimer = setTimeout(showHere, 250);               // wait until the selection settles
  });

  /* ---------- UI ---------- */

  function icon(name) {
    return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + ICONS[name] + '"/></svg>';
  }

  function button(action, label, name) {
    return '<button type="button" class="df-reader__btn" data-reader="' + action + '" aria-label="' + label +
      '" title="' + label + '">' + icon(name) + "</button>";
  }

  function options(pairs, selected) {
    return pairs.map(function (p) {
      return '<option value="' + esc(p[0]) + '"' + (String(p[0]) === String(selected) ? " selected" : "") + ">" + esc(p[1]) + "</option>";
    }).join("");
  }

  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  function buildBar() {
    var bar = document.createElement("div");
    bar.className = "df-reader";
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "Read this page aloud");
    bar.innerHTML =
      '<button type="button" class="df-reader__listen" data-reader="toggle" aria-expanded="false">' +
        icon("listen") + "<span>Listen</span></button>" +
      '<div class="df-reader__panel" hidden>' +
        '<div class="df-reader__group">' +
          button("prev", "Previous block", "prev") +
          button("play", "Play", "play") +
          button("restart", "Restart from the top", "restart") +
          button("stop", "Stop", "stop") +
          button("next", "Next block", "next") +
        "</div>" +
        '<label class="df-reader__field"><span>Speed</span><select data-reader="rate">' +
          options(SPEEDS.map(function (s) { return [s, s + "×"]; }), settings.rate) + "</select></label>" +
        '<label class="df-reader__field df-reader__volume" title="Volume">' + icon("volume") +
          '<input type="range" min="0" max="1" step="0.05" data-reader="volume" aria-label="Volume"></label>' +
        '<label class="df-reader__field"><span>Language</span><select data-reader="lang">' +
          options(config.languages.map(function (l) { return [l.code, l.label]; }), settings.lang) + "</select></label>" +
        '<label class="df-reader__field"><span>Accent</span><select data-reader="accent"></select></label>' +
        '<label class="df-reader__field"><span>Voice</span><select data-reader="gender">' +
          options(GENDERS, settings.gender) + "</select></label>" +
        '<label class="df-reader__field"><select data-reader="voice" aria-label="Voice name"></select></label>' +
        '<label class="df-reader__field df-reader__check"><input type="checkbox" data-reader="follow"><span>Auto-scroll</span></label>' +
        '<span class="df-reader__status" aria-live="polite"></span>' +
      "</div>";
    return bar;
  }

  function fillLanguageControls() {
    if (!state) return;
    var lang = language(settings.lang);
    state.bar.querySelector('[data-reader="accent"]').innerHTML =
      options(lang.accents.map(function (a) { return [a.code, a.label]; }), accentOf(lang).code);
    var c = candidates(lang);
    var current = voiceFor(lang);
    var select = state.bar.querySelector('[data-reader="voice"]');
    select.innerHTML = c.list.length
      ? c.list.map(function (v) {
          var g = genderOf(v);
          var label = v.name + (g ? ", " + g : "") + (v.localService ? "" : " (online)");
          return '<option value="' + esc(v.name) + '"' + (current && v.name === current.name ? " selected" : "") + ">" + esc(label) + "</option>";
        }).join("")
      : '<option value="">System default</option>';
    if (state.status === "idle") setStatus(c.note);
  }

  function openPanel() {
    var panel = state.bar.querySelector(".df-reader__panel");
    if (!panel.hidden) return;
    panel.hidden = false;
    state.bar.querySelector('[data-reader="toggle"]').setAttribute("aria-expanded", "true");
    fillLanguageControls();
  }

  function updateButtons() {
    if (!state) return;
    var playBtn = state.bar.querySelector('[data-reader="play"]');
    var label = state.status === "playing" ? "Pause" : state.status === "paused" ? "Resume" : "Play";
    playBtn.innerHTML = icon(state.status === "playing" ? "pause" : "play");
    playBtn.setAttribute("aria-label", label);
    playBtn.title = label;
    state.bar.classList.toggle("df-reader--active", state.status !== "idle");
    state.bar.classList.toggle("df-reader--paused", state.status === "paused");
  }

  function wire(bar) {
    var panel = bar.querySelector(".df-reader__panel");
    var toggle = bar.querySelector('[data-reader="toggle"]');
    bar.querySelector('[data-reader="volume"]').value = String(settings.volume);
    bar.querySelector('[data-reader="follow"]').checked = settings.follow;
    fillLanguageControls();

    bar.addEventListener("click", function (e) {
      var b = e.target.closest("[data-reader]");
      if (!b || b.tagName !== "BUTTON") return;
      var action = b.getAttribute("data-reader");
      if (action === "toggle") {
        if (panel.hidden) { openPanel(); if (state.status === "idle") play(false); }
        else { panel.hidden = true; toggle.setAttribute("aria-expanded", "false"); }
      } else if (action === "play") {
        state.status === "playing" ? pause() : play(false);
      } else if (action === "restart") {
        restart();
      } else if (action === "stop") {
        stop();
      } else if (action === "prev") {
        jump(-1);
      } else if (action === "next") {
        jump(1);
      }
    });

    bar.addEventListener("change", function (e) {
      var action = e.target.getAttribute("data-reader");
      var value = e.target.value;
      if (action === "rate") settings.rate = parseFloat(value);
      else if (action === "lang") settings.lang = value;
      else if (action === "accent") { settings.accents[settings.lang] = value; delete settings.voices[settings.lang]; }
      else if (action === "gender") { settings.gender = value; delete settings.voices[settings.lang]; }
      else if (action === "voice") settings.voices[settings.lang] = value;
      else if (action === "follow") settings.follow = e.target.checked;
      else if (action === "volume") { saveSettings(); restartChunk(); return; }
      if (action === "lang" || action === "accent" || action === "gender") fillLanguageControls();
      saveSettings();
      if (action !== "follow") restartChunk();
    });

    // volume: remember while dragging; the change event above restarts the sentence when the slider is released
    bar.querySelector('[data-reader="volume"]').addEventListener("input", function (e) {
      settings.volume = parseFloat(e.target.value);
    });
  }

  /* ---------- lifecycle ---------- */

  function mount() {
    if (state) stop();
    hideHere();                                         // instant navigation: leave the old page silently
    document.querySelectorAll(".df-reader").forEach(function (b) { b.remove(); });
    var root = document.querySelector(".md-content article");
    if (!root || document.querySelector(".df-reader-off")) { state = null; return; }
    var bar = buildBar();
    root.insertBefore(bar, root.firstChild);
    state = {
      root: root, bar: bar, statusEl: bar.querySelector(".df-reader__status"),
      segments: [], seg: 0, chunk: 0, status: "idle", token: 0, utterance: null
    };
    wire(bar);
  }

  function voicesChanged() {
    genderCache = {};
    fillLanguageControls();
  }

  if (typeof synth.addEventListener === "function") synth.addEventListener("voiceschanged", voicesChanged);
  else synth.onvoiceschanged = voicesChanged;

  window.addEventListener("pagehide", function () { synth.cancel(); });

  // a small hook for tests and for other scripts
  window.dfReader = {
    segments: function () {
      var root = document.querySelector(".md-content article");
      return root ? collectSegments(root).map(function (s) { return s.text.replace(/\s+/g, " ").trim(); }) : [];
    },
    state: function () { return state ? { status: state.status, seg: state.seg, chunk: state.chunk } : null; },
    playFromSelection: function () { playFromSelection(); },
    stop: function () { stop(); }
  };

  if (window.document$ && typeof window.document$.subscribe === "function") window.document$.subscribe(mount);
  else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
