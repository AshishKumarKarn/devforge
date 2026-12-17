# DevForge — The Personal Engineering Academy

A static learning site for senior Java engineers preparing for Senior, Lead, Staff and Architect roles.
Built with MkDocs and Material for MkDocs, written in Markdown, diagrams in Mermaid, deployed to GitHub Pages
by GitHub Actions. No proprietary tools are needed.

| Course | Status | Content |
|---|---|---|
| Core Java Masterclass | active | 16 chapters, 51 lessons |
| High-Level Design Masterclass | active | 16 chapters, 61 lessons including 24 system designs |
| Quick Revision Academy | active | 22 standalone refreshers (11 Java, 11 HLD) |
| 19 further courses | planned | listed on the roadmap only; no placeholder lessons |

## Repository structure

```text
.
├── mkdocs.yml                  site configuration and navigation
├── requirements.txt            pinned Python toolchain
├── data/
│   ├── courses.yml             active and planned courses (drives landing page, roadmap, sidebar)
│   └── references.yml          every external reference, keyed; lessons cite keys
├── hooks/devforge.py           turns lesson front matter into meta bar, objectives,
│                               prerequisites, related topics and references
├── overrides/                  Material theme overrides: home.html, planned.html, main.html
├── docs/
│   ├── index.md                landing page (layout in overrides/home.html)
│   ├── core-java/              Core Java Masterclass
│   ├── hld/                    High-Level Design Masterclass
│   ├── quick-revision/         Quick Revision Academy
│   ├── planned/                roadmap page for planned courses
│   ├── library.md              bookmarks and progress (stored in the browser)
│   └── assets/                 CSS, JS, vendored Mermaid, self-hosted fonts, SVG diagrams
├── tools/
│   ├── SnippetCheck.java       compiles and runs Java snippets in the docs
│   ├── check_diagrams.py       renders every Mermaid diagram in headless Chrome
│   └── check_references.py     checks every reference URL and prints live titles
└── .github/workflows/deploy.yml  build, validate, deploy
```

## Local development

Requirements: Python 3.11 or newer. For the validators also a JDK (26 or newer) and Chrome or Chromium.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdocs serve                      # http://127.0.0.1:8000, reloads on change
mkdocs build --strict             # production build into site/, fails on any warning
```

### Validators

```bash
java tools/SnippetCheck.java [path-filter]      # e.g. core-java/07  (single-file source launch)
python tools/check_diagrams.py [path-filter]     # set CHROME=/path/to/chrome if not found
python tools/check_references.py [-v]            # network access required
```

`SnippetCheck` conventions inside Markdown:

- A Java block with `title="Name.java"` is compiled as a complete program. If it is followed by a
  ```` ```text title="Output" ```` block, the program is run and its output must match exactly.
- An untitled Java block is parsed as a fragment.
- First line `// preview` compiles with `--enable-preview`; `// does not compile` expects failure.

## Writing a lesson

Front matter is optional but recommended:

```yaml
---
level: Senior                     # Foundation | Intermediate | Senior | Staff
priority: critical                # shows "High interview priority"
objectives:
  - Explain ...
prereqs: [core-java/11-jvm/index.md]
related: [hld/05-caching/index.md]
refs: [jls17, gc-g1]              # keys from data/references.yml
---
```

The hook inserts the meta bar, objectives and prerequisites after the title, and appends
**Related topics** and **References** (grouped into official, papers and supplementary). Do not write those
two sections by hand. Unknown paths or reference keys fail the build. Interview questions use
`??? question "..."` blocks; the landing page counts them.

Add the page to `nav` in `mkdocs.yml`. Diagrams: Mermaid fences, or original SVG in `docs/assets/diagrams/`.
Never hotlink external images.

## Launching a planned course

1. Create `docs/<slug>/index.md` and its lessons.
2. Add the course to `nav` in `mkdocs.yml`.
3. Move its entry in `data/courses.yml` from `planned` to `active` (add `tagline`, `accent`, `highlights`).

The landing page, roadmap and sidebar update automatically.

## Deploying to GitHub Pages

1. Create a GitHub repository and push this project to the `main` branch.
2. In the repository, open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Push to `main` (or run the workflow manually under **Actions**). The workflow:
   - builds with `mkdocs build --strict`, with `SITE_URL` taken from the Pages configuration,
     so the site works under the project subpath (`https://<user>.github.io/<repo>/`);
   - compiles and runs every Java snippet on JDK 26;
   - renders every Mermaid diagram in headless Chrome;
   - uploads the site and deploys it to Pages.
4. Pull requests run the same build and validation without deploying.

Internal links and anchors are validated by MkDocs itself (`validation:` in `mkdocs.yml` with `--strict`).
External references are checked separately with `tools/check_references.py`, because external sites
rate-limit and would make CI flaky.

For a custom domain, add `docs/CNAME` and configure the domain in **Settings → Pages**.

## Design notes

- Dark-first theme (navy and charcoal with blue, cyan and violet accents), with a light palette toggle.
- Lightweight 3D on the landing page only: a small canvas graph that pauses when scrolled out of view and
  respects `prefers-reduced-motion`. No WebGL library.
- Mermaid is vendored and lazy-loaded only on pages that contain diagrams. Fonts are self-hosted.
- Bookmarks and lesson completion are stored in `localStorage`; nothing leaves the browser.
- Ambient background music is a possible future enhancement. It is not implemented, and if added it
  must be opt-in, never autoplay.

## Content standards

- Facts are checked against official sources (OpenJDK JEPs and release pages, the JLS and JVMS, Oracle
  GC guides, RFCs, vendor documentation, original papers); supplementary articles are labelled as such.
- Preview, incubator, final, deprecated and removed features are distinguished explicitly.
- In the system design case studies, architectures are interview-oriented proposals. Publicly
  documented facts about real companies appear in boxes marked *Documented fact* with a cited source.
- Capacity estimates state their assumptions and show the calculation.

## Known limitations

- Java snippets are validated on JDK 26 (the newest JDK available in the build environment).
  JDK 27 facts are taken from the JEPs and release notes, not executed.
- Experiments quoted in the GC and JMM chapters (pause logs, object sizes, reordering counts) were
  measured on one machine (Apple M1, JDK 26). Your numbers will differ; the lessons say how to reproduce them.
- External links can rot. Run `tools/check_references.py` periodically.
- Material for MkDocs announced end of life for May 2027, with Zensical as its successor.
  The site builds with pinned versions; plan a migration before then.
- Progress and bookmarks live in one browser and are not synchronised.
