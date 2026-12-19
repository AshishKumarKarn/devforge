# DevForge — The Personal Engineering Academy

A static learning site for senior Java engineers preparing for Senior, Lead, Staff and Architect roles.
Built with MkDocs and Material for MkDocs, written in Markdown, diagrams in Mermaid, deployed to GitHub Pages
by GitHub Actions. No proprietary tools are needed.

| Course | Status | Content |
|---|---|---|
| Core Java Masterclass | active | 17 chapters, 56 lessons, including concurrency in practice |
| High-Level Design Masterclass | active | Foundations (20 groups, 93 concept pages, including security building blocks and operating at scale) plus 16 chapters including 24 system designs |
| Hibernate and JPA | active | persistence context, mapping and ids, associations, fetching and N+1, queries, locking, batching and caching, Spring Data JPA, migrations and testing, interview questions, SQL observed on Hibernate 7.4 |
| Microservices | active | service boundaries from change history, API contracts and versioning, timeouts and deadline propagation, Resilience4j observed, events and idempotent consumers, sagas and the outbox, discovery and load balancing, service security, tracing, contract testing, zero-downtime deploys, interview questions |
| Kafka and Messaging | active | the partitioned log and keys, producer defaults and idempotence, consumer groups and KIP-848 rebalances, ISR and durability, transactions and exactly-once, compaction, Kafka Streams, Connect and CDC, schema evolution, operations, Spring Kafka in production, interview questions |
| Redis and Caching | active | data structures and encodings observed on Redis 8.8, the event loop and pipelining, caching patterns and stampedes, expiry and eviction, RDB and AOF, replication and Sentinel, cluster slots, transactions and Lua, rate limiting and fenced locks, streams, Spring Data Redis defaults, operations, interview questions |
| Spring Security | active | the filter chain observed, authentication and the security context, password storage costs, sessions, CSRF, headers and CORS, JWT resource servers, OAuth2 login and clients with PKCE, URL, method and object authorization, multiple chains, testing, production hardening, interview questions |
| Docker and Kubernetes | active | containers from namespaces and cgroups, layered Java images, the JVM under container limits (observed), reconciliation, rollouts, probes and graceful shutdown, Services and networking, scheduling and QoS, config, secrets and StatefulSets, autoscaling, debugging, interview questions |
| AWS and Cloud Architecture | active | Regions, AZs and static stability, IAM policy evaluation, compute choices and Lambda, VPC networking, S3 and SigV4 presigned URLs, Aurora and DynamoDB, SQS, SNS and EventBridge, resilience and multi-region, the Java SDK, cost and Well-Architected, interview questions |
| JVM Performance Engineering | active | methodology and tail latency, coordinated omission, JMH, the JIT and escape analysis, allocation and GC pressure, collectors compared on one workload, JFR, leaks and native memory, scalability, false sharing and pinning, startup with the AOT cache, interview questions |
| Design Patterns | active | patterns in modern Java, creational, structural and behavioural GoF patterns as runnable programs, patterns inside Spring and the JDK observed, enterprise patterns, anti-patterns and refactoring, interview questions |
| DevOps and CI/CD | active | DORA metrics observed on this site's own pipeline, trunk-based CI and flaky tests, pipeline security, versioning and supply chain, feature flags and canary analysis, infrastructure as code and GitOps, SLOs and incidents |
| JavaScript, React and Angular | active | JavaScript semantics and the event loop, TypeScript 7, browser rendering and Web Vitals, React 19 rendering, keys and effects, Angular 22 signals, DI and RxJS, SSR and hydration, front-end security with Spring, every example run |
| SQL and Database Engineering | active | SQL fundamentals, window functions and CTEs, schema design, indexing, query plans, isolation and MVCC, locking, PostgreSQL and InnoDB internals, scaling and operations, interview questions, MySQL behaviour verified on a live server |
| Data Structures and Algorithms | active | complexity, arrays and hashing, two pointers, binary search, stacks, linked lists, trees, heaps, graphs, union-find, backtracking, dynamic programming, greedy, tries and bits, strategy and mocks, all solutions runnable |
| Java Concurrency | active | ConcurrentHashMap and queue internals, fork/join, lock-free structures, design patterns, structured concurrency and scoped values, reactive streams, jcstress and JMH testing, scalability, interview questions |
| Spring Framework and Spring Boot | active | container and lifecycle, proxies, auto-configuration, configuration, MVC and REST, transactions, virtual threads and WebFlux, testing, production, interview questions |
| Low-Level Design | active | SOLID, modelling, patterns, concurrency-safe design, 7 machine-coding problems solved as runnable Java |
| AI Engineering | active | LLM internals, prompting, vector search, RAG, agents and MCP, evaluation, serving, safety, fine-tuning, inference internals, agent architectures, LLMOps, AI system design interviews, mock interviews and drills |
| Behavioural Interviews | active | what is scored, STAR, story bank, conflict, failure, leadership, question bank |
| Engineering and Technical Leadership | active | staff role, design docs, decisions and ADRs, strategy, large projects, influence, growing engineers, DORA and incidents, leadership interviews |
| Quick Revision Academy | active | 22 standalone refreshers (11 Java, 11 HLD) |

## Repository structure

```text
.
├── mkdocs.yml                  site configuration and navigation
├── requirements.txt            pinned Python toolchain
├── data/
│   ├── courses.yml             active and planned courses (drives landing page, roadmap, sidebar)
│   ├── references.yml          every external reference, keyed; lessons cite keys
│   └── narrations.yml          spoken descriptions of the SVG diagrams, for the page reader
├── hooks/devforge.py           turns lesson front matter into meta bar, objectives,
│                               prerequisites, related topics and references; expands
│                               auto: nav entries and <!-- topic-map --> markers
├── hooks/narrate.py            turns Mermaid source into a spoken description (page reader)
├── templates/topic.md          starting point for a new Foundations topic
├── overrides/                  Material theme overrides: home.html, planned.html, main.html
├── docs/
│   ├── index.md                landing page (layout in overrides/home.html)
│   ├── core-java/              Core Java Masterclass
│   ├── hld/                    High-Level Design Masterclass
│   │   └── 00-foundations/     concept deep dives, one folder per group (auto-generated nav)
│   ├── hibernate-jpa/          Hibernate and JPA (auto-generated nav)
│   ├── microservices/          Microservices (auto-generated nav)
│   ├── kafka/                  Kafka and Messaging (auto-generated nav)
│   ├── redis/                  Redis and Caching (auto-generated nav)
│   ├── spring-security/        Spring Security (auto-generated nav)
│   ├── kubernetes/             Docker and Kubernetes (auto-generated nav)
│   ├── aws/                    AWS and Cloud Architecture (auto-generated nav)
│   ├── jvm-performance/        JVM Performance Engineering (auto-generated nav)
│   ├── design-patterns/        Design Patterns (auto-generated nav)
│   ├── devops/                 DevOps and CI/CD (auto-generated nav)
│   ├── frontend/               JavaScript, React and Angular (auto-generated nav)
│   ├── databases/              SQL and Database Engineering (auto-generated nav)
│   ├── dsa/                    Data Structures and Algorithms (auto-generated nav)
│   ├── java-concurrency/       Java Concurrency (auto-generated nav)
│   ├── spring-boot/            Spring Framework and Spring Boot (auto-generated nav)
│   ├── lld/                    Low-Level Design (auto-generated nav: 01-foundations, 02-problems)
│   ├── ai/                     AI Engineering (auto-generated nav)
│   ├── behavioural/            Behavioural Interviews (auto-generated nav)
│   ├── leadership/             Engineering and Technical Leadership (auto-generated nav)
│   ├── quick-revision/         Quick Revision Academy
│   ├── planned/                roadmap page for planned courses
│   ├── library.md              bookmarks and progress (stored in the browser)
│   └── assets/                 CSS, JS, vendored Mermaid, self-hosted fonts, SVG diagrams
├── tools/
│   ├── SnippetCheck.java       compiles and runs Java snippets in the docs
│   ├── check_diagrams.py       renders every Mermaid diagram in headless Chrome
│   ├── check_references.py     checks every reference URL and prints live titles
│   ├── check_reader.py         reads three pages with a simulated voice and checks the reader
│   └── check_planner.py        drives the interview planner: suggest, edit, save, tick, budgets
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
python tools/check_reader.py                     # after mkdocs build; needs Chrome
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

## Adding HLD Foundations topics (no configuration needed)

`docs/hld/00-foundations/` is generated from its folder structure. In `mkdocs.yml` it is a single entry:

```yaml
- "00. Foundations": auto:hld/00-foundations
```

The hook expands any `auto:<folder>` nav value into that folder's pages: `index.md` first, then files and
sub-folders sorted by name. Sub-folders become sidebar sections titled by their `index.md` heading. Names
starting with `_` are ignored (useful for drafts). Any page containing `<!-- topic-map -->` gets a generated
list of the pages below its folder, with each page's title, `level` and `summary` from front matter.

- **New topic in an existing group**: copy `templates/topic.md` to
  `docs/hld/00-foundations/<NN-group>/<NN-topic>.md`, fill it in, build. The `NN-` prefix sets the order.
- **New group**: create `docs/hld/00-foundations/<NN-group>/index.md` with a `# Title`, a `summary:` in
  front matter and `<!-- topic-map -->` in the body, then add topics to it.
- **Reorder**: rename the prefixes. Update any links that point to renamed files (the strict build reports them).
- **New references**: add a key to `data/references.yml`, then cite it in `refs:`.
- The same `auto:` mechanism works for any other folder, so a future course can use it too.

## My Notes

Every lesson and chapter has a **My Notes** tab on the right edge (`docs/assets/js/notes.js`,
`docs/assets/css/notes.css`). It opens a panel that collapses again with its close button or Esc.

- **This page**: one note per page, saved as you type. **Quote selection** adds the text selected in
  the lesson as a `>` quote. Deleting needs a second click.
- **All notes**: every note, newest first, searchable, each linking back to its page. Export as JSON
  (to back up or move) or Markdown (to read elsewhere); import merges and keeps the newer copy of each note.
- Pages with a note get a small amber mark in the left navigation, and **My library** lists all notes.
- Storage: this browser only, in localStorage `devforge.notes`, keyed by the page path (the same key
  bookmarks use). All access goes through one asynchronous store (`all`, `get`, `put`, `remove`,
  `merge`); `window.dfNotes.useStore(store)` swaps in a backend-backed one without touching the UI.
- Checked in CI by `tools/check_notes.py` (headless Chrome).

## Page reader

Every page has a **Listen** bar above the title (`docs/assets/js/reader.js`, `docs/assets/css/reader.css`).
It uses the browser's built-in speech (Web Speech API), so nothing is sent to a server and there is no cost.

- Controls: play, pause, resume, restart from the top, stop, previous and next block; speed, volume,
  accent (American, British, Australian), female or male voice, a specific voice, and auto-scroll. Settings are kept in the browser.
- **Continue to next page** (on by default): when a page has been read to the end, the reader counts
  down three seconds, opens the next page and keeps reading. It stops at the end of a course (a
  top-level section of the navigation, such as AI Engineering or Low-Level Design) and says so.
  Stop or Play during the countdown cancels it.
- **Layout**: the chevron collapses the settings row; the minimize button shrinks the bar to a
  round accent-coloured button (click or tap to open it again; drag it with the mouse, or on a phone
  touch and hold, then drag). Drag the bar by its grip to float it anywhere; the dock button, a
  double-click on the grip, or Home on the focused grip puts it back. Arrow keys move the focused
  grip or round button. All of it is remembered across pages.
- **Read from here**: select any text (double-click a word, or long-press on a phone) and a button
  appears over it; reading starts at the beginning of that word and continues down the page.
- The block being read is highlighted and the page scrolls with it; the current word is highlighted
  when the voice reports word positions (most local voices do; some online voices do not).
- Code examples are announced by file name and skipped. Program output blocks are skipped.
- **Diagrams are narrated.** At build time `hooks/narrate.py` turns each Mermaid diagram into
  sentences ("Client to Server: GET /app.js. Server replies to Client: 200 app.js."), stored in a
  `data-df-narration` attribute. When the generated text is not clear enough, write the narration
  yourself; it replaces the generated one:

  ````markdown
  ```mermaid
  xychart-beta
      %% narration: Response time stays near 10 ms until about 70 percent utilisation,
      %% narration: then doubles with every halving of the remaining headroom.
      title "Response time versus utilisation"
      ...
  ```
  ````

- **Images** are read from `data/narrations.yml` (keyed by file name), or else their alt text.
- **Narrations are enforced by the build.** `mkdocs build` fails when a diagram's narration leaves out
  any of its node labels, messages or classes, when an image under `assets/diagrams/` has no entry in
  `data/narrations.yml`, or when any other image has no alt text of a few words. A new diagram or
  image is therefore readable aloud the moment it is added.
- Add `class="df-reader-skip"` to anything the reader should ignore.

### Accents and voices

The reader speaks English, with an **American** (default), **British** or **Australian** accent, and a
**female** voice by default. All of it is configuration in `mkdocs.yml` under `extra.reader`:

```yaml
reader:
  languages:
    - code: en
      label: English
      accents:                       # the first one is the default
        - {code: en-US, label: American}
        - {code: en-GB, label: British}
        - {code: en-AU, label: Australian}
  default_gender: female
  voice_genders:                     # preference order, and how gender is inferred
    female: [Samantha, Ava, Karen, Kate, ...]
    male: [Evan, Aaron, Daniel, ...]
  exclude_voices: [Albert, Bells, Zarvox, ...]   # novelty voices, never offered
```

- **Choosing a voice**: voices installed on the device come first (they start instantly, report word
  positions and have no time limit), then the names in `voice_genders` in the order listed. Browsers
  do not say whether a voice is female or male, so the reader infers it from the name; add new names
  as you meet them.
- **Reliability**: every sentence is watched. A sentence the speech engine drops is retried once and
  then skipped with a note; a lost end event is detected; a sentence straight after a cancel is
  delayed slightly (Chrome ignores it otherwise); and Chrome's 15-second cut-off for online voices
  is avoided by keeping them alive. Sentences are at most 200 characters.
- **Slow or silent?** Install a better on-device voice and pick it under Voice. On macOS: System
  Settings, Accessibility, Spoken Content, System voice, Manage voices (for example Ava or Zoe,
  Premium or Enhanced). On Windows: Settings, Time and language, Speech. Online voices
  ("Google US English") depend on the network and start more slowly.
- Saved settings from earlier versions keep speed, volume and layout, but return to the new voice
  defaults once.
- Another accent is one more line under `accents`; another language is one more entry under
  `languages` (with an optional `script` regex so text in that script uses its voice).

## Interview planner

The home page ends with an **Interview planner**; the same component appears in My library.

1. Choose the time until the interview (3 days to 6 months), the study time per day and the courses.
2. **Suggest a roadmap** builds a draft from `data/planner.yml`: the first plan whose `max_days` covers the
   horizon walks its `pick` rules in order and adds matching lessons while they fit the budget
   (days x minutes per day; each lesson costs its reading time x `study_factor`). `share` caps a rule
   at a fraction of the budget so short plans stay mixed. Lessons are scheduled learn, practise, revise and
   grouped by day (up to two weeks) or by week.
3. Remove topics, add any lesson from the searchable list, then **Done, save my plan**.
4. The saved plan has its own checkboxes, stored in `localStorage` (`devforge.plan`), separate from each
   lesson's Mark complete. Edit topics keeps existing ticks.

The lesson catalogue (title, course, section, reading minutes, priority) is generated at build time from the
navigation and written with the rules to `site/assets/data/planner.json`; the browser fetches it only when the
planner is shown. Tune the roadmap by editing `data/planner.yml`; no code change is needed.

**Extending it (for example with an agent):** roadmap generation sits behind a provider interface in
`docs/assets/js/planner.js`:

```js
window.dfPlanner.register("agent", async (request, data) => {
  // request: {days, minutesPerDay, focus: ["core-java", ...]}; data: {rules, courses, items}
  // return [{u, t, f, s, min, phase: "learn" | "practise" | "revise", done: false}, ...]
});
window.dfPlanner.provider = "agent";
```

The editor, saving and tracking work unchanged with any provider.

## Launching a planned course

1. Create `docs/<slug>/index.md` and its lessons.
2. Add the course to `nav` in `mkdocs.yml`, either page by page or as `- Title: auto:<slug>` so the sidebar follows the folder (`NN-` prefixes set the order).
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
- The page reader depends on the voices installed on the reader's device and browser; generated
  diagram narrations describe structure and can be clumsy for dense diagrams (override them with
  `%% narration:` lines).
