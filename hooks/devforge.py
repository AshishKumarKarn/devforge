"""MkDocs hook that turns lesson front matter into DevForge page furniture.

Front matter understood by this hook (all optional):
  level:      Foundation | Intermediate | Senior | Staff
  priority:   critical          -> "High interview priority" chip
  objectives: [..]              -> learning objectives panel (Markdown allowed)
  prereqs:    [..]              -> prerequisites (Markdown or a docs-relative .md path)
  related:    [path.md, ..]     -> related topics (docs-relative)
  refs:       [key, ..]         -> references resolved from data/references.yml
"""
import html
import math
import pathlib
import posixpath
import re

import yaml
from mkdocs.exceptions import PluginError
from mkdocs.structure.nav import Link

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


def _body(path):
    return FRONT.sub("", path.read_text("utf-8"))


def _lessons(files, slug):
    return [f for f in files.documentation_pages()
            if f.src_uri.startswith(slug + "/") and f.src_uri != f"{slug}/index.md"]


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
    for item in nav.items:
        if item.is_section and any(c.is_page and c.file.src_uri == "planned/index.md"
                                   for c in item.children):
            for course in COURSES["planned"]:
                link = Link(course["title"], f"planned/#{course['slug']}")
                link.parent = item
                item.children.append(link)
    return nav


def on_env(env, config, files):
    env.globals.update(df_courses=COURSES, df_stats=_stats)
    return env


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
