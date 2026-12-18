"""Turns Mermaid diagram source into a spoken description for the page reader.

The reader cannot "see" a rendered diagram, so at build time each diagram gets a
plain-language narration in a data-df-narration attribute. Narrations are generated
from the diagram's structure (who sends what to whom, what leads to what, which
state follows which, the values of a chart).

When the generated text would not explain a complex diagram well, write it yourself
as one or more comment lines at the top of the diagram; Mermaid ignores them:

    %% narration: Three layers each retry three times, so one user request
    %% narration: becomes 27 calls to the database.

Supported: flowchart/graph, sequenceDiagram, stateDiagram(-v2), xychart-beta, gantt,
classDiagram, timeline. Anything else falls back to the labels it contains.
"""
import html
import re

OVERRIDE = re.compile(r"^\s*%%\s*narration:\s*(.*)$", re.M)
SKIP_LINE = re.compile(r"^(%%|style\b|classDef\b|class\s+\w+(,\w+)*\s+\w+\s*$|linkStyle\b|click\b|direction\b|accTitle\b|accDescr\b)")


def clean(label):
    """Label text as it should be spoken."""
    s = html.unescape(label or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'`":
        s = s[1:-1]
    s = re.sub(r"<br\s*/?>", ", ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[*_`]{1,2}([^*_`]+)[*_`]{1,2}", r"\1", s)
    s = s.replace("#quot;", '"').replace("&quot;", '"')
    s = re.sub(r"\s+", " ", s).strip(" ,")
    return s


def sentence(s):
    s = s.strip()
    return s if not s or s[-1] in ".!?:" else s + "."


def join_names(items):
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


# ---------------------------------------------------------------- flowchart

SHAPES = [("[[", "]]"), ("[(", ")]"), ("((", "))"), ("([", "])"), ("[/", "/]"), ("[\\", "\\]"),
          ("{{", "}}"), ("[", "]"), ("(", ")"), ("{", "}"), (">", "]")]
NODE_ID = re.compile(r"\s*([A-Za-z0-9_][\w.-]*)")
TEXT_EDGE = re.compile(r"\s*(?:--|==|-\.)\s+([^|>\n\-=.][^|>\n]*?)\s*(-->|==>|\.->|---)\s*")
EDGE = re.compile(r"\s*(<?(?:-{2,}|={2,}|-\.+-)(?:>|o|x)?|<?-\.->|~~~)\s*(?:\|\s*([^|]*?)\s*\|)?\s*")


def _shape(line, pos):
    """Parses a node shape at pos; returns (label, is_decision, new_pos) or None."""
    for open_, close in SHAPES:
        if line.startswith(open_, pos):
            start = pos + len(open_)
            if start < len(line) and line[start] == '"':           # quoted label: find the closing quote first
                q = line.find('"', start + 1)
                end = line.find(close, q + 1) if q > 0 else -1
            else:
                end = line.find(close, start)
            if end < 0:
                return None
            return clean(line[start:end]), open_ in ("{", "{{"), end + len(close)
    return None


def _nodes(line, pos, labels, decisions):
    """Parses `A["x"] & B` at pos; returns (ids, new_pos)."""
    ids = []
    while True:
        m = NODE_ID.match(line, pos)
        if not m:
            return ids, pos
        node, pos = m.group(1), m.end()
        shape = _shape(line, pos)
        if shape:
            label, decision, pos = shape
            if label:
                labels[node] = label
            if decision:
                decisions.add(node)
        ids.append(node)
        amp = re.match(r"\s*&\s*", line[pos:])
        if not amp:
            return ids, pos
        pos += amp.end()


def flowchart(lines):
    labels, decisions, edges, groups, group_of, order = {}, set(), [], [], {}, []
    members = {}                                                  # group title -> node ids and nested group titles
    for raw in lines[1:]:
        line = raw.strip()
        if not line or SKIP_LINE.match(line):
            continue
        if line.startswith("subgraph"):
            rest = line[len("subgraph"):].strip()
            m = NODE_ID.match(rest)
            title = rest
            if m:
                shape = _shape(rest, m.end())
                title = shape[0] if shape else rest
                if shape and shape[0]:
                    labels[m.group(1)] = clean(title)
            if groups:
                members.setdefault(groups[-1], []).append(("group", clean(title)))
            groups.append(clean(title))
            members.setdefault(clean(title), [])
            continue
        if line == "end":
            if groups:
                groups.pop()
            continue
        pos = 0
        left, pos = _nodes(line, pos, labels, decisions)
        for n in left:
            group_of.setdefault(n, groups[-1] if groups else None)
            if n not in order:
                order.append(n)
                if groups:
                    members[groups[-1]].append(("node", n))
        while left and pos < len(line):
            m = TEXT_EDGE.match(line, pos) or EDGE.match(line, pos)
            if not m:
                break
            text_edge = m.re is TEXT_EDGE
            arrow = m.group(2) if text_edge else m.group(1)
            label = clean(m.group(1) if text_edge else (m.group(2) or ""))
            pos = m.end()
            right, pos = _nodes(line, pos, labels, decisions)
            for n in right:
                group_of.setdefault(n, groups[-1] if groups else None)
                if n not in order:
                    order.append(n)
                    if groups:
                        members[groups[-1]].append(("node", n))
            directed = ">" in arrow
            for a in left:
                for b in right:
                    edges.append((a, b, label, directed, arrow.startswith("<")))
            left = right

    def name(n):
        return labels.get(n, n).replace(": ", ", ")

    def subject(names):
        text = join_names(names)
        return text + "," if "," in text else text

    # adjacent edges into the same target with the same label are spoken together: "a, b and d lead to P"
    merged = []
    for e in edges:
        last = merged[-1] if merged else None
        if last and last[1] == e[1] and last[2] == e[2] and last[3] == e[3] and len(last[0]) and e[0] not in last[0] \
                and e[0] not in decisions and last[0][0] not in decisions and not any(x[0] == e[0] for x in edges if x is not e and x[1] != e[1]):
            last[0].append(e[0])
            continue
        merged.append(([e[0]], e[1], e[2], e[3], e[4]))
    out, announced, connected = [], None, set()
    i = 0
    while i < len(merged):
        sources = merged[i][0]
        a = sources[0]
        group = group_of.get(a)
        if group and group != announced:
            out.append(sentence(f"In {group}"))
            announced = group
        if len(sources) > 1:                                   # several sources into one target
            _, b, lbl, directed, _ = merged[i]
            connected.update(sources + [b])
            names = [name(s) for s in sources]
            counted = []
            for n in dict.fromkeys(names):
                k = names.count(n)
                counted.append(f"{n} ({k} of them)" if k > 1 else n)
            verb = "lead to" if directed else "are connected to"
            out.append(sentence(f"{subject(counted)} {verb} {name(b)}" + (f" ({lbl})" if lbl else "")))
            i += 1
            continue
        # consecutive edges from the same source are spoken together
        run = [merged[i]]
        while i + 1 < len(merged) and len(merged[i + 1][0]) == 1 and merged[i + 1][0][0] == a and merged[i + 1][3] == merged[i][3]:
            i += 1
            run.append(merged[i])
        i += 1
        for _, b, _, _, _ in run:
            connected.update((a, b))
        if a in decisions:
            branches = [f"if {lbl}, {name(b)}" if lbl else name(b) for _, b, lbl, _, _ in run]
            out.append(sentence(f"{name(a)}? {'; '.join(branches)}"))
        elif not run[0][3]:
            out.append(sentence(f"{subject([name(a)])} is connected to {join_names([name(b) for _, b, *_ in run])}"))
        else:
            parts = [f"{name(b)} ({lbl})" if lbl else name(b) for _, b, lbl, _, _ in run]
            verb = "exchanges with" if run[0][4] else "leads to"
            out.append(sentence(f"{subject([name(a)])} {verb} {join_names(parts)}"))
    lonely = [n for n in order if n not in connected]
    by_group = {}
    for n in lonely:
        by_group.setdefault(group_of.get(n), []).append(name(n))
    for g, names in by_group.items():
        if g:
            out.append(sentence(f"{g.replace(': ', ', ')} contains {join_names(names)}"))
        else:
            out.append(sentence(("Also shown: " if out else "") + join_names(names)))
    spoken = " ".join(out).lower()
    for g, items in members.items():                              # groups not yet named: say what they hold
        if g and g.replace(": ", ", ").lower() not in spoken and items:
            names = [name(v) if k == "node" else v.replace(": ", ", ") for k, v in items]
            out.append(sentence(f"{g.replace(': ', ', ')} contains {join_names(names)}"))
    return " ".join(out)


# ---------------------------------------------------------------- sequence

MSG = re.compile(r"^([\w.]+)\s*(-{1,2}>>|-{1,2}>|-{1,2}x|-{1,2}\))\s*[+-]?\s*([\w.]+)\s*:\s*(.*)$")
PARTICIPANT = re.compile(r"^(?:participant|actor)\s+([\w.-]+)(?:\s+as\s+(.+))?$")
NOTE = re.compile(r"^note\s+(?:over|left of|right of)\s+[^:]+:\s*(.*)$", re.I)
BLOCKS = {"loop": "Repeatedly, {}:", "par": "In parallel, {}:", "and": "And at the same time, {}:", "alt": "If {}:",
          "else": "Otherwise, {}:", "opt": "Optionally, if {}:", "critical": "Critical section, {}:",
          "break": "Stop if {}:", "option": "Or, {}:"}


def sequence(lines):
    names, order, out = {}, [], []
    for raw in lines[1:]:
        line = raw.strip()
        if not line or line.startswith("%%") or line in ("end", "autonumber") or line.startswith(("activate", "deactivate", "rect", "box")):
            continue
        m = PARTICIPANT.match(line)
        if m:
            names[m.group(1)] = clean(m.group(2) or m.group(1))
            order.append(m.group(1))
            continue
        m = MSG.match(line)
        if m:
            a, arrow, b, text = m.groups()
            for p in (a, b):
                if p not in order:
                    order.append(p)
            na, nb, text = names.get(a, a), names.get(b, b), clean(text)
            if a == b:
                out.append(sentence(f"{na}: {text}" if text else na))
                continue
            verb = "replies to" if arrow.startswith("--") else "to"
            out.append(sentence(f"{na} {verb} {nb}: {text}" if text else f"{na} {verb} {nb}"))
            continue
        m = NOTE.match(line)
        if m:
            out.append(sentence(f"Note: {clean(m.group(1))}"))
            continue
        word, _, rest = line.partition(" ")
        if word in BLOCKS:
            label = clean(rest) or ("this" if word != "else" else "")
            out.append(BLOCKS[word].format(label).replace(", :", ":").replace(" :", ":"))
    head = sentence("Between " + join_names([names.get(p, p) for p in order])) if order else ""
    return " ".join([head] + out).strip()


# ---------------------------------------------------------------- state

def state(lines):
    names, out = {}, []
    for raw in lines[1:]:
        line = raw.strip()
        if not line or line.startswith("%%") or line in ("}",):
            continue
        m = re.match(r'^state\s+"([^"]+)"\s+as\s+(\w+)', line)
        if m:
            names[m.group(2)] = clean(m.group(1))
            continue
        m = re.match(r"^(\[\*\]|[\w.-]+)\s*-->\s*(\[\*\]|[\w.-]+)\s*(?::\s*(.*))?$", line)
        if not m:
            continue
        a, b, label = m.group(1), m.group(2), clean(m.group(3) or "")
        n = lambda s: names.get(s, re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s))
        if a == "[*]":
            out.append(sentence(f"It starts in {n(b)}"))
        elif b == "[*]":
            out.append(sentence(f"{n(a)} ends" + (f" when {label}" if label else "")))
        else:
            out.append(sentence(f"From {n(a)} to {n(b)}" + (f" when {label}" if label else "")))
    return "State diagram. " + " ".join(out)


# ---------------------------------------------------------------- charts and lists

def xychart(lines):
    title, xs, xt, yt, series = "", [], "", "", []
    for raw in lines[1:]:
        line = raw.strip()
        if line.startswith("title"):
            title = clean(line[5:])
        elif line.startswith("x-axis"):
            m = re.match(r'x-axis\s+("[^"]*"|\S+)?\s*\[(.*)\]', line)
            if m:
                xt = clean(m.group(1) or "")
                xs = [clean(x) for x in m.group(2).split(",")]
        elif line.startswith("y-axis"):
            m = re.match(r'y-axis\s+("[^"]*")', line)
            yt = clean(m.group(1)) if m else ""
        else:
            m = re.match(r"(line|bar)\s*(\"[^\"]*\")?\s*\[(.*)\]", line)
            if m:
                series.append((m.group(1), clean(m.group(2) or ""), [v.strip() for v in m.group(3).split(",")]))
    out = [sentence(f"Chart: {title}") if title else "Chart."]
    if xt or yt:
        out.append(sentence(f"Horizontal axis: {xt}. Vertical axis: {yt}"))
    for i, (kind, name, values) in enumerate(series, 1):
        pairs = "; ".join(f"at {x}, {v}" for x, v in zip(xs, values)) if xs else ", ".join(values)
        out.append(sentence(f"{name or f'{kind.capitalize()} {i}'}: {pairs}"))
    return " ".join(out)


def gantt(lines):
    out = []
    for raw in lines[1:]:
        line = raw.strip()
        if line.startswith("title"):
            out.append(sentence(clean(line[5:])))
        elif line.startswith("section"):
            out.append(clean(line[7:]) + ":")
        elif ":" in line and not line.startswith(("dateFormat", "axisFormat", "excludes", "todayMarker", "tickInterval")):
            name, _, spec = line.partition(":")
            parts = [p.strip() for p in spec.split(",") if p.strip()]
            when = [p for p in parts if re.match(r"^[\d-]+$", p) or p.startswith("after")]
            dur = [p for p in parts if re.match(r"^\d+[smhdw]$", p)]
            span = f", from {when[0]} to {when[1]}" if len(when) > 1 else (f", from {when[0]}" if when else "")
            out.append(sentence(clean(name) + span + (f", for {dur[0]}" if dur else "")))
    return "Timeline. " + " ".join(out)


CLASS_REL = re.compile(r'^(\w+)\s*(?:"([^"]*)")?\s*(<\|--|--\|>|<\|\.\.|\.\.\|>|\*--|--\*|o--|--o|<--|-->|<\.\.|\.\.>|--|\.\.)\s*(?:"([^"]*)")?\s*(\w+)\s*(?::\s*(.*))?$')
CLASS_VERBS = {"<|--": ("{b} extends {a}", True), "--|>": ("{a} extends {b}", False),
               "<|..": ("{b} implements {a}", True), "..|>": ("{a} implements {b}", False),
               "*--": ("{a} is made of {b}", False), "--*": ("{b} is made of {a}", True),
               "o--": ("{a} holds {b}", False), "--o": ("{b} holds {a}", True),
               "-->": ("{a} uses {b}", False), "<--": ("{b} uses {a}", True),
               "..>": ("{a} depends on {b}", False), "<..": ("{b} depends on {a}", True),
               "--": ("{a} is linked to {b}", False), "..": ("{a} is linked to {b}", False)}


def _member(text):
    """('method', name) or ('field', name) for a class member line such as +park(Vehicle) Ticket."""
    s = re.sub(r"~[^~]*~", "", text).strip().lstrip("+-#~").rstrip("$*").strip()
    if "(" in s:
        return "method", s.split("(")[0].strip().split()[-1] if s.split("(")[0].strip() else s
    if ":" in s:                                                  # name: Type
        return "field", s.split(":")[0].strip()
    return "field", s.split()[-1] if s.split() else s


def class_diagram(lines):
    classes, rels, current = {}, [], None

    def cls(name):
        return classes.setdefault(name, {"kind": "", "fields": [], "methods": []})

    def add(name, text):
        text = text.strip()
        if not text:
            return
        if text.startswith("<<"):
            cls(name)["kind"] = clean(text.strip("<> "))
            return
        kind, member = _member(text)
        if member:
            cls(name)[kind + "s"].append(member)

    for raw in lines[1:]:
        line = raw.strip()
        if not line or SKIP_LINE.match(line):
            continue
        if current:
            if line.startswith("}"):
                current = None
            else:
                add(current, line)
            continue
        m = re.match(r"^class\s+(\w+)(?:~[^~]*~)?\s*(?:\[\s*\"[^\"]*\"\s*\])?\s*(\{)?(.*)$", line)
        if m:
            name, brace, rest = m.groups()
            cls(name)
            if brace:
                body = rest.strip()
                if body.endswith("}"):
                    for part in body[:-1].split(";"):
                        add(name, part)
                else:
                    current = name
                    add(name, body)
            continue
        m = re.match(r"^<<(.+?)>>\s*(\w+)$", line)
        if m:
            cls(m.group(2))["kind"] = clean(m.group(1))
            continue
        m = CLASS_REL.match(line)
        if m:
            a, ma, arrow, mb, b, label = m.groups()
            cls(a), cls(b)
            text = CLASS_VERBS[arrow][0].format(a=a, b=b)
            if ma or mb:
                first, second = (mb, ma) if CLASS_VERBS[arrow][1] else (ma, mb)
                text += f", {clean(first or 'one')} to {clean(second or 'one')}"
            if label:
                text += f" ({clean(label)})"
            rels.append(sentence(text))
            continue
        m = re.match(r"^(\w+)\s*:\s*(.+)$", line)
        if m:
            add(m.group(1), m.group(2))

    parts = []
    for name, c in classes.items():
        desc = name
        if c["kind"]:
            desc += ", " + ("an " if c["kind"][0].lower() in "aeiou" else "a ") + c["kind"]
        details = []
        if c["fields"]:
            details.append(("field " if len(c["fields"]) == 1 else "fields ") + join_names(c["fields"]))
        if c["methods"]:
            details.append(("method " if len(c["methods"]) == 1 else "methods ") + join_names(c["methods"]))
        if details:
            desc += ", with " + " and ".join(details)
        parts.append(sentence(desc))
    head = f"Class diagram with {len(classes)} classes." if len(classes) != 1 else "Class diagram with one class."
    return " ".join([head] + parts + (["Relationships:"] + rels if rels else []))


def timeline(lines):
    out = []
    for raw in lines[1:]:
        line = raw.strip()
        if line.startswith("title"):
            out.append(sentence(clean(line[5:])))
        elif line.startswith("section"):
            out.append(clean(line[7:]) + ":")
        elif ":" in line:
            period, _, events = line.partition(":")
            out.append(sentence(f"{clean(period)}: {clean(events.replace(' : ', ', '))}"))
    return "Timeline. " + " ".join(out)


def fallback(src):
    labels = [clean(m) for m in re.findall(r'"([^"]+)"', src)]
    return "Diagram. " + sentence(join_names(labels[:20])) if labels else "Diagram."


def narrate(source):
    src = html.unescape(source).replace("\r", "")
    override = [m.strip() for m in OVERRIDE.findall(src)]
    if override:
        return " ".join(override)
    lines = [l for l in src.split("\n") if l.strip()]
    if not lines:
        return ""
    kind = lines[0].strip().split()[0]
    try:
        if kind in ("flowchart", "graph"):
            text = flowchart(lines)
        elif kind == "sequenceDiagram":
            text = sequence(lines)
        elif kind.startswith("stateDiagram"):
            text = state(lines)
        elif kind == "xychart-beta":
            text = xychart(lines)
        elif kind == "gantt":
            text = gantt(lines)
        elif kind == "classDiagram":
            text = class_diagram(lines)
        elif kind == "timeline":
            text = timeline(lines)
        else:
            text = fallback(src)
    except Exception:          # a narration must never break the build
        text = fallback(src)
    return re.sub(r"\s+", " ", text).strip() or fallback(src)


def uncovered(source, narration):
    """Labels, messages and class names in a diagram that its narration does not mention.

    The build fails when this is not empty, so every diagram is fully readable aloud the moment
    it is added; fix it by rewording the diagram or with %% narration: lines."""
    src = html.unescape(source).replace("\r", "")
    if OVERRIDE.search(src):
        return []
    spoken = narration.lower()
    lines = [l.strip() for l in src.split("\n") if l.strip()]
    kind = lines[0].split()[0] if lines else ""
    wanted = []
    if kind in ("flowchart", "graph"):
        wanted = [x for t in re.findall(r'\["([^"]+)"\]|\("([^"]+)"\)|\{"([^"]+)"\}', src) for x in t if x]
    elif kind == "sequenceDiagram":
        wanted = [m.group(4) for m in (MSG.match(l) for l in lines) if m and m.group(4).strip()]
    elif kind == "classDiagram":
        wanted = re.findall(r"^\s*class\s+(\w+)", src, re.M)
    missing = []
    for w in wanted:
        c = clean(w)
        if c and c.lower() not in spoken and c.replace(": ", ", ").lower() not in spoken:
            missing.append(c)
    return missing
