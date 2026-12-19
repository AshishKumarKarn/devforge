"""MkDocs hook that turns lesson front matter into DevForge page furniture.

Front matter understood by this hook (all optional):
  level:      Foundation | Intermediate | Senior | Staff
  priority:   critical          -> "High interview priority" chip
  objectives: [..]              -> learning objectives panel (Markdown allowed)
  prereqs:    [..]              -> prerequisites (Markdown or a docs-relative .md path)
  related:    [path.md, ..]     -> related topics (docs-relative)
  refs:       [key, ..]         -> references resolved from data/references.yml

Every "## Engineering scenario" heading also gets a one-line note saying the scenario is illustrative.
"""
import html
import json
import math
import pathlib
import posixpath
import re

import yaml
from mkdocs.exceptions import PluginError
from mkdocs.structure.nav import Link

import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from narrate import narrate, uncovered  # noqa: E402  (spoken descriptions of diagrams for the page reader)

ROOT = pathlib.Path(__file__).resolve().parent.parent
COURSES = yaml.safe_load((ROOT / "data/courses.yml").read_text("utf-8"))
REFS = yaml.safe_load((ROOT / "data/references.yml").read_text("utf-8"))
KINDS = {
    "official": "Official documentation",
    "paper": "Papers",
    "supplementary": "Supplementary reading",
}
FENCE = re.compile(r"^( *)(`{3,})[^\n]*\n.*?^\1\2\s*$", re.S | re.M)
FRONT = re.compile(r"\A---\n.*?\n---\n", re.S)
_stats = {}
SCENARIO = re.compile(r"^(## Engineering scenario\b[^\n]*\n)", re.M)
SCENARIO_NOTE = ('<p class="df-illustrative">Illustrative scenario: a composite of situations '
                 'that come up in practice, with realistic numbers. It is not a report from a named '
                 'company.</p>\n\n')


def _body(path):
    return FRONT.sub("", path.read_text("utf-8"))


def _lessons(files, slug):
    return [f for f in files.documentation_pages()
            if f.src_uri.startswith(slug + "/") and f.src_uri != f"{slug}/index.md"]


# --- Auto-generated navigation and topic maps -------------------------------------------
# In mkdocs.yml, a nav entry whose value is "auto:<docs-relative folder>" expands into that
# folder's pages: index.md first, then files and sub-folders sorted by name (use NN- prefixes).
# Sub-folders become sections titled by their index.md heading. Names starting with "_" are skipped.
# A page containing <!-- topic-map --> gets a generated list of every page below its folder.
AUTO = "auto:"
TOPIC_MAP = "<!-- topic-map -->"


def _front(path):
    m = FRONT.match(path.read_text("utf-8"))
    return (yaml.safe_load(m.group(0).strip("-\n")) or {}) if m else {}


def _title(path):
    m = re.search(r"^# (.+)$", _body(path), re.M)
    return m.group(1).strip() if m else path.stem.split("-", 1)[-1].replace("-", " ").capitalize()


def _children(folder):
    return sorted(p for p in folder.iterdir()
                  if not p.name.startswith(("_", ".")) and p.name != "index.md"
                  and (p.is_dir() or p.suffix == ".md"))


def _auto_nav(folder, docs):
    items = []
    if (folder / "index.md").exists():
        items.append((folder / "index.md").relative_to(docs).as_posix())
    for p in _children(folder):
        if p.is_dir():
            items.append({_title(p / "index.md") if (p / "index.md").exists() else p.name: _auto_nav(p, docs)})
        else:
            items.append(p.relative_to(docs).as_posix())
    return items


def _expand(nav, docs):
    if isinstance(nav, list):
        return [_expand(i, docs) for i in nav]
    if isinstance(nav, dict):
        return {k: _expand(v, docs) for k, v in nav.items()}
    if isinstance(nav, str) and nav.startswith(AUTO):
        folder = docs / nav[len(AUTO):].strip("/")
        if not folder.is_dir():
            raise PluginError(f"nav: auto folder '{folder}' does not exist")
        return _auto_nav(folder, docs)
    return nav


def on_config(config):
    config["nav"] = _expand(config["nav"], pathlib.Path(config["docs_dir"]))
    return config


def _topic_map(page, root):
    """Markdown list of every page below the folder of `page`, grouped by sub-folder."""
    folder = pathlib.Path(page.file.abs_src_path).parent
    base = posixpath.dirname(page.file.src_uri)

    def link(p):
        return posixpath.relpath(p.relative_to(root).as_posix(), base)

    def rows(where):
        out = []
        for p in (c for c in _children(where) if c.is_file()):
            meta = _front(p)
            level = f" `{meta['level']}`" if meta.get("level") else ""
            summary = f" — {meta['summary']}" if meta.get("summary") else ""
            out.append(f"- [{_title(p)}]({link(p)}){level}{summary}")
        return out

    lines = rows(folder)
    for sub in (c for c in _children(folder) if c.is_dir()):
        idx = sub / "index.md"
        lines += ["", f"### [{_title(idx)}]({link(idx)})" if idx.exists() else f"### {sub.name}", ""]
        if idx.exists() and _front(idx).get("summary"):
            lines += [_front(idx)["summary"], ""]
        lines += rows(sub)
    return "\n".join(lines) + "\n"


def on_files(files, config):
    per_course, diagrams, questions = {}, 0, 0
    for course in COURSES["active"]:
        lessons = _lessons(files, course["slug"])
        per_course[course["slug"]] = len(lessons)
        for f in lessons:
            text = _body(pathlib.Path(f.abs_src_path))
            diagrams += len(re.findall(r"^\s*```mermaid", text, re.M)) + text.count(".svg)")
            questions += len(re.findall(r"^\?\?\?\+? question", text, re.M))
    _stats.update(lessons=sum(per_course.values()), diagrams=diagrams,
                  questions=questions, per_course=per_course)
    return files


def on_nav(nav, config, files):
    """Append one link per planned course to the Planned section (no empty pages are created)."""
    _catalogue_from(nav)
    for item in nav.items:
        if item.is_section and any(c.is_page and c.file.src_uri == "planned/index.md"
                                   for c in item.children):
            for course in COURSES["planned"]:
                link = Link(course["title"], f"planned/#{course['slug']}")
                link.parent = item
                item.children.append(link)
    return nav


def _covered(docs):
    """Resolve each planned course's `covered` docs paths to {title, url}; fail on a missing page."""
    for course in COURSES["planned"]:
        links = []
        for rel in course.get("covered", []):
            path = docs / rel
            if not path.exists():
                raise PluginError(f"data/courses.yml: planned course '{course['slug']}' covers unknown page '{rel}'")
            url = rel[:-len("index.md")] if rel.endswith("index.md") else rel[:-3] + "/"
            links.append({"title": _title(path), "url": url})
        course["covered_links"] = links


def on_env(env, config, files):
    _covered(pathlib.Path(config["docs_dir"]))
    env.globals.update(df_courses=COURSES, df_stats=_stats)
    return env


# --- Interview planner catalogue ---------------------------------------------------------
# Every lesson in sidebar order, with what the planner needs. Written to assets/data/planner.json
# together with data/planner.yml, and fetched by docs/assets/js/planner.js only when used.
PLANNER = yaml.safe_load((ROOT / "data/planner.yml").read_text("utf-8"))
_catalogue = []
_SKIP = {"index.md", "library.md", "planned/index.md"}


def _catalogue_from(nav):
    _catalogue.clear()
    slugs = {c["slug"] for c in COURSES["active"]}
    for page in nav.pages:
        src = page.file.src_uri
        course = src.split("/")[0]
        if src in _SKIP or course not in slugs or src == f"{course}/index.md":
            continue
        path = pathlib.Path(page.file.abs_src_path)
        body = _body(path)
        if TOPIC_MAP in body and src.endswith("/index.md") and len(body) < 2500:
            continue  # group overview pages that are only a topic map
        meta = _front(path)
        focus = src.split("/")[1] if course == "quick-revision" else course
        section = page.parent.title if page.parent else ""
        _catalogue.append({"u": page.url, "t": _title(path), "c": course, "f": focus, "s": section,
                           "m": _minutes(body), "p": 1 if meta.get("priority") == "critical" else 0})


def on_post_build(config):
    out = pathlib.Path(config["site_dir"]) / "assets/data/planner.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    courses = [{"slug": c["slug"], "title": c["title"], "accent": c.get("accent", "blue")}
               for c in COURSES["active"] if c["slug"] != "quick-revision"]
    out.write_text(json.dumps({"rules": PLANNER, "courses": courses, "items": _catalogue},
                              ensure_ascii=False, separators=(",", ":")), "utf-8")


def _minutes(markdown):
    code = "".join(m.group(0) for m in FENCE.finditer(markdown))
    prose = FENCE.sub("", markdown)
    words = len(re.findall(r"\w[\w'-]*", prose))
    return max(1, math.ceil(words / 200 + len(re.findall(r"\w+", code)) / 220))


def _link(target, page, files):
    f = files.get_file_from_path(target)
    if f is None:
        raise PluginError(f"{page.file.src_uri}: unknown docs path '{target}' in front matter")
    m = re.search(r"^# (.+)$", _body(pathlib.Path(f.abs_src_path)), re.M)
    title = m.group(1).strip() if m else target
    rel = posixpath.relpath(target, posixpath.dirname(page.file.src_uri) or ".")
    return f"[{title}]({rel})"


def _panel(meta, page, files):
    out = []
    if meta.get("objectives"):
        out.append('!!! objectives "Learning objectives"\n')
        out += [f"    - {o}" for o in meta["objectives"]]
        out.append("")
    if meta.get("prereqs"):
        items = [_link(p, page, files) if str(p).endswith(".md") else str(p) for p in meta["prereqs"]]
        out.append("**Prerequisites:** " + " · ".join(items))
        out.append("{ .df-prereqs }\n")
    return "\n".join(out)


def _meta_bar(meta, markdown, page):
    slug = page.file.src_uri.split("/")[0]
    chips = [f'<span class="df-chip">{_minutes(markdown)} min read</span>']
    if meta.get("level"):
        lvl = html.escape(meta["level"])
        chips.append(f'<span class="df-chip df-chip--{lvl.lower()}">{lvl}</span>')
    if meta.get("priority") == "critical":
        chips.append('<span class="df-chip df-chip--critical">High interview priority</span>')
    return (
        f'<div class="df-meta" data-df-lesson data-course="{slug}">{"".join(chips)}'
        '<span class="df-meta__actions">'
        '<button type="button" class="df-btn" data-df-bookmark aria-pressed="false">Bookmark</button>'
        '<button type="button" class="df-btn" data-df-done aria-pressed="false">Mark complete</button>'
        "</span></div>"
    )


def _references(keys, page):
    missing = [k for k in keys if k not in REFS]
    if missing:
        raise PluginError(f"{page.file.src_uri}: unknown reference keys {missing}")
    out = ["\n## References\n"]
    for kind, label in KINDS.items():
        rows = [REFS[k] for k in keys if REFS[k]["kind"] == kind]
        if rows:
            out.append(f"**{label}**\n")
            out += [f"- [{r['title']}]({r['url']})" for r in rows]
            out.append("")
    return "\n".join(out)


def on_page_markdown(markdown, page, config, files):
    meta, src = page.meta, page.file.src_uri
    slug = src.split("/")[0]
    if src == f"{slug}/index.md" and slug in _stats.get("per_course", {}):
        bar = (f'<div class="df-course-progress" data-course="{slug}" '
               f'data-total="{_stats["per_course"][slug]}"></div>')
        return re.sub(r"^(# .+)$", lambda m: m.group(1) + "\n\n" + bar, markdown, count=1, flags=re.M)
    if TOPIC_MAP in markdown:
        markdown = markdown.replace(TOPIC_MAP, _topic_map(page, pathlib.Path(config["docs_dir"])))
    markdown = SCENARIO.sub(lambda m: m.group(1) + "\n" + SCENARIO_NOTE, markdown)
    if slug not in _stats.get("per_course", {}) or "/" not in src:
        return markdown
    head = _meta_bar(meta, markdown, page) + "\n\n" + _panel(meta, page, files)
    markdown = re.sub(r"^(# .+)$", lambda m: m.group(1) + "\n\n" + head, markdown, count=1, flags=re.M)
    if meta.get("related"):
        markdown += "\n\n## Related topics\n\n" + "\n".join(
            f"- {_link(p, page, files)}" for p in meta["related"]) + "\n"
    if meta.get("refs"):
        markdown += "\n" + _references(meta["refs"], page)
    return markdown


# ---------------------------------------------------------------- page reader narrations

MERMAID_DIV = re.compile(r'<div class="df-mermaid">(.*?)</div>', re.S)
IMG = re.compile(r'<img\b([^>]*?)\bsrc="([^"]+)"([^>]*)>')
IMAGE_NARRATIONS = yaml.safe_load((ROOT / "data/narrations.yml").read_text("utf-8")) or {}


def _narration_attr(text):
    return ' data-df-narration="' + html.escape(text, quote=True) + '"'


def on_page_content(html_text, page, config, files):
    """Adds spoken descriptions for the page reader: every Mermaid diagram, and images listed
    in data/narrations.yml (other images are read from their alt text)."""
    where = page.file.src_uri

    def diagram(m):
        spoken = narrate(m.group(1))
        missing = uncovered(m.group(1), spoken)
        if not spoken or spoken == "Diagram." or missing:
            raise PluginError(f"{where}: the page reader cannot narrate a diagram fully (not spoken: {missing[:5] or 'everything'}). "
                              "Reword it, or add '%% narration: ...' lines at its top (see hooks/narrate.py).")
        return '<div class="df-mermaid"' + _narration_attr(spoken) + ">" + m.group(1) + "</div>"

    html_text = MERMAID_DIV.sub(diagram, html_text)

    def image(m):
        name = posixpath.basename(m.group(2))
        text = IMAGE_NARRATIONS.get(name)
        alt = re.search(r'\balt="([^"]*)"', m.group(0))
        if "/diagrams/" in m.group(2) and not text and "data-df-narration" not in m.group(0):
            raise PluginError(f"{where}: diagram image {name} has no narration in data/narrations.yml for the page reader")
        if not text and "data-df-narration" not in m.group(0) and len((alt.group(1) if alt else "").split()) < 3:
            raise PluginError(f"{where}: image {name} needs alt text of a few words, or an entry in data/narrations.yml, for the page reader")
        if not text or "data-df-narration" in m.group(0):
            return m.group(0)
        return "<img" + m.group(1) + 'src="' + m.group(2) + '"' + _narration_attr(" ".join(text.split())) + m.group(3) + ">"

    return IMG.sub(image, html_text)
