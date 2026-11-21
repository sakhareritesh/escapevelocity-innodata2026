# EscapeVelocity — Product Strategy & Architecture

> The plan to make judges say "what the fuck did you build"

---

## Two Modes, One Engine

EscapeVelocity works in **two modes** that share the same analysis + AI pipeline:

```
MODE 1: WEB APP (GitHub repos)              MODE 2: CLI (Local projects)
─────────────────────────────              ──────────────────────────────
User pastes GitHub URL                      Judge gives local project folder
         │                                           │
         ▼                                           ▼
   Web dashboard                              Terminal command
   clicks "Analyze"                            $ ev analyze .
         │                                           │
         ▼                                           ▼
   Server clones repo                         CLI scans locally
   Server runs Cartographer                   CLI runs Cartographer
         │                                           │
         ▼                                           ▼
   Results in Supabase                        Results shown in terminal
   Dashboard shows results                    + pushed to web dashboard
         │                                           │
         ▼                                           ▼
      ┌──────────────────────────────────────────────┐
      │        SAME AI PIPELINE (Phase 4-6)          │
      │   Architect → Specifier → Implementer →      │
      │   Tester → Validator → Certified Tasks       │
      └──────────────────────────────────────────────┘
```

---

## The CLI: `ev`

### Why `ev`?

- 2 characters — fastest possible to type
- Stands for **E**scape **V**elocity
- Same pattern as `gh` (GitHub CLI), `uv` (Python package manager), `rg` (ripgrep)
- Professional developer tool feel, not a toy

### Installation

```bash
# Option 1: pip install (permanent)
pip install escapevelocity

# Option 2: pipx (isolated, recommended)
pipx install escapevelocity

# Option 3: uvx (zero-install, one-shot)
uvx escapevelocity analyze .
```

After install, `ev` command is globally available. No `python -m`, no scripts.

### Tech Stack for CLI

| Library | Purpose | Why |
|---------|---------|-----|
| **Typer** | CLI framework | Type hints for args, auto-generated help, built on Click. Modern standard. |
| **Rich** | Terminal UI | Tables, progress bars, panels, syntax highlighting, colors, spinners. Makes terminal output look professional. |
| **httpx** | HTTP client | Push results to dashboard API. Async support. |

### Commands

```bash
# Core commands
ev analyze .                    # Analyze current directory
ev analyze /path/to/project     # Analyze any directory
ev analyze . --push             # Analyze + push results to web dashboard
ev analyze . --json             # Output raw JSON (for CI/scripting)

# Dashboard connection
ev login                        # Store API token (interactive)
ev login --token <TOKEN>        # Store API token (CI/non-interactive)
ev status                       # Show connection status + recent analyses

# Generate tasks (Phase 4 — uses Claude API)
ev generate .                   # Full pipeline: analyze + generate tasks
ev generate . --count 5         # Generate exactly 5 tasks
ev generate . --difficulty hard # Target difficulty level
```

### Where to Run the CLI (Monorepo Answer)

**Always run at the project root.** Period.

```
my-project/              <── Run `ev analyze .` HERE
├── frontend/            (React, Next.js, Vue — JS/TS files detected)
├── backend/             (Python, Go, Java — detected automatically)
├── shared/              (common types — detected)
├── docker-compose.yml
└── README.md
```

The CLI does NOT care about project structure. It:
1. Walks the entire directory tree recursively
2. Skips junk dirs (`node_modules`, `.git`, `__pycache__`, `venv`, `dist`, `build`, etc.)
3. Detects languages per-file by extension
4. Parses every supported file with tree-sitter
5. Builds cross-directory dependency graphs

A monorepo with frontend + backend just shows up as mixed languages:

```
$ ev analyze .

  EscapeVelocity Analysis
  ════════════════════════

  Project: my-project
  Path:    /home/user/my-project

  Languages
  ─────────
  TypeScript   45.2%  ████████████████░░░░░░░░░░
  Python       38.1%  █████████████░░░░░░░░░░░░░
  CSS           8.3%  ███░░░░░░░░░░░░░░░░░░░░░░░
  HTML          5.1%  ██░░░░░░░░░░░░░░░░░░░░░░░░
  JSON          3.3%  █░░░░░░░░░░░░░░░░░░░░░░░░░

  Stats
  ─────
  Total Files:       1,247
  Modules Parsed:      483
  Total LOC:        52,891
  Call Graph Edges:  8,334
  Extension Points:  1,205

  Top 10 Extension Points (Task Candidates)
  ──────────────────────────────────────────
  #   Score   Type              Name                    File
  1   0.892   api_endpoint      create_order            backend/app/api/orders.py
  2   0.871   react_component   CheckoutForm            frontend/src/components/Checkout.tsx
  3   0.845   data_transform    normalize_address       backend/app/services/address.py
  4   0.832   middleware        auth_middleware          backend/app/middleware/auth.py
  5   0.819   hook              useCartState            frontend/src/hooks/useCart.ts
  ...

  Analysis completed in 2.34s
```

No config file needed. No setup. Just `ev analyze .` and it works.

### Push to Dashboard

```bash
# First time: connect to your EscapeVelocity dashboard
$ ev login
  Enter your dashboard URL: https://your-app.vercel.app
  Enter your API token: ev_tok_xxxxxxxxxxxx
  ✓ Connected to EscapeVelocity dashboard

# Analyze and push
$ ev analyze . --push
  ...analysis output...
  ✓ Results pushed to dashboard
  → View at: https://your-app.vercel.app/projects/abc123
```

The token is stored at `~/.config/escapevelocity/config.json`. Subsequent commands auto-attach it.

### Config File (Optional, Advanced)

`.evconfig.yml` at project root — completely optional:

```yaml
# Only needed for custom behavior
exclude:
  - "tests/fixtures/**"
  - "docs/**"
max_file_size: 1MB
languages:
  - python
  - typescript
  - go
```

99% of users will never need this. The defaults just work.

---

## Database Strategy

### What Gets Stored Where

| Data | Size | Storage | Cost |
|------|------|---------|------|
| Analysis results (JSON) | ~50-200 KB per project | Supabase DB | Free tier: 500MB = thousands of projects |
| Generated tasks (JSON) | ~10-50 KB per task | Supabase DB | Same free tier |
| Repository metadata | ~1 KB per repo | Supabase DB | Negligible |
| GitHub repo snapshots | 5-100 MB per snapshot | Supabase Storage | Free tier: 1GB = ~10-20 repos |
| CLI project source code | 0 bytes on server | Stays on user's machine | $0 |

**Key insight:** CLI mode sends ONLY the analysis JSON (~100KB) to the dashboard. Source code never leaves the user's machine. This means:
- No storage cost for local projects
- No upload time (even for 1GB projects)
- No security concerns about code leaving the machine
- Supabase free tier is more than enough

### Database Schema Changes

```sql
-- Add source_type to repositories table
ALTER TABLE repositories ADD COLUMN source_type TEXT NOT NULL DEFAULT 'github';
-- 'github' = cloned from GitHub URL
-- 'cli'    = analyzed locally via CLI, results pushed to dashboard

-- Add nullable URL (CLI repos have no URL)
ALTER TABLE repositories ALTER COLUMN url DROP NOT NULL;

-- Add cli_analyses table for direct pushes from CLI
CREATE TABLE cli_analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_name TEXT NOT NULL,
    project_path TEXT,              -- local path (for reference only)
    source_type TEXT DEFAULT 'cli',
    result JSONB NOT NULL,          -- full Cartographer analysis JSON
    created_at TIMESTAMPTZ DEFAULT now()
);
```

### No Docker Needed for Deployment

| Component | Deploy To | Cost |
|-----------|----------|------|
| Next.js frontend | Vercel | Free |
| FastAPI backend | Railway / Render | Free tier |
| Supabase (DB + Storage) | Supabase Cloud | Free tier |
| Redis (ARQ queue) | Upstash | Free tier (10K commands/day) |

Total deployment cost: **$0**

Docker is only needed for Phase 5 (sandbox execution of generated code) — that runs server-side and judges never see it.

---

## Project Package Structure

```
escapevelocity/
├── backend/                    # FastAPI web app
│   ├── app/
│   │   ├── analysis/           # Cartographer engine (shared with CLI)
│   │   ├── api/                # REST endpoints
│   │   ├── agents/             # Claude AI agents (Phase 4)
│   │   ├── pipeline/           # Task generation pipeline
│   │   ├── sandbox/            # Docker sandbox (Phase 5)
│   │   └── ...
│   └── requirements.txt
│
├── cli/                        # CLI package (NEW)
│   ├── pyproject.toml          # Package config, entry point: ev
│   ├── src/
│   │   └── escapevelocity/
│   │       ├── __init__.py
│   │       ├── cli.py          # Typer app, commands
│   │       ├── display.py      # Rich terminal output
│   │       ├── config.py       # Token storage, settings
│   │       ├── push.py         # Dashboard API client
│   │       └── analysis/       # Symlink or copy of backend/app/analysis/
│   └── README.md
│
├── frontend/                   # Next.js web app
│
└── shared/                     # Shared analysis engine (extracted)
    └── analysis/               # The core: parser, graphs, complexity, etc.
```

### Code Sharing Between CLI and Backend

The analysis engine (`parser.py`, `graphs.py`, `complexity.py`, `extension_points.py`, `cartographer.py`, `conventions.py`, `models.py`) is the same code used by both:
- Backend: imports from `app.analysis.*`
- CLI: imports from `escapevelocity.analysis.*`

Best approach: extract to a `shared/analysis/` package, both import from there.
Or simpler for hackathon: CLI has its own copy of the analysis modules. Duplication is fine for a demo.

---

## Implementation Priority

### What to Build Next (in order)

```
PRIORITY 1: Phase 4 — AI Pipeline (THE CORE PRODUCT)
─────────────────────────────────────────────────────
This is what makes EscapeVelocity more than a code scanner.
Without this, we're just showing AST stats.

  → Architect agent (task selection with MMR diversity)
  → Specifier agent (requirements generation)
  → Implementer agent (reference code)
  → Tester agent (feature + regression tests)
  → Web UI for pipeline progress + task viewer

Time estimate: 2-3 days
Impact: 10/10 — this IS the product


PRIORITY 2: Phase 5 — Validation (THE QUALITY PROOF)
─────────────────────────────────────────────────────
5-gate validation proves our tasks actually work.
Judges can run any generated task and verify it.

  → Docker sandbox execution
  → Build gate, test gates
  → Mutation testing (≥70% kill rate)
  → Validation report UI

Time estimate: 1-2 days
Impact: 9/10 — proves quality, not just generation


PRIORITY 3: CLI Tool — `ev analyze .`
─────────────────────────────────────
The "developer experience" wow factor.
Judges run it on their own project, see instant results.

  → Typer + Rich CLI
  → Local analysis mode
  → Push to dashboard
  → Terminal output formatting

Time estimate: 1 day
Impact: 8/10 — impressive demo, practical tool


PRIORITY 4: Frontend Polish + Demo Flow
───────────────────────────────────────
Make everything look production-ready.

  → Pipeline progress view (real-time)
  → Task browser with code viewer
  → Validation report cards
  → Landing page

Time estimate: 1 day
Impact: 7/10 — presentation matters
```

---

## The "Holy Shit" Demo Script

### For judges (5-minute demo):

**Act 1: Web App (1 min)**
```
"Here's EscapeVelocity. I paste a GitHub URL..."
→ Paste Flask repo URL
→ Click Analyze
→ Show extension points, language breakdown, complexity
"Our Cartographer parsed 83 modules across 12 languages in under a second."
```

**Act 2: CLI (1 min)**
```
"But what if the repo is local? Judges, give me any project folder."
→ cd into the folder
→ Run: ev analyze .
→ Rich terminal output with languages, stats, extension points
"Same analysis engine, runs locally. Code never leaves your machine."
→ Run: ev analyze . --push
"And it's on the dashboard now."
```

**Act 3: Task Generation (2 min)**
```
"Now the real magic. Let me generate coding tasks from Flask."
→ Click "Generate Tasks" on Flask snapshot
→ Show real-time pipeline: Architect selecting → Specifier writing → Implementer coding → Tester testing
→ Show 3-5 generated tasks with requirements, reference implementation, tests
"Each task has clear requirements, a working reference implementation, and tests that actually pass."
```

**Act 4: Validation (1 min)**
```
"But how do we know these tasks are good? Five-gate validation."
→ Show validation running: build, feature tests, regression tests, mutation testing
→ Show kill rate: 85%
"Our mutation testing proves the tests catch real bugs. 85% kill rate — 
that means if you introduce a bug, there's an 85% chance our tests catch it."
```

**Drop the mic.**

---

## Technical Decisions Summary

| Decision | Choice | Reason |
|----------|--------|--------|
| CLI framework | Typer + Rich | Modern, type-safe, beautiful terminal output |
| CLI command name | `ev` | 2 chars, memorable, matches brand |
| Package name | `escapevelocity` | Clean, professional, no `-cli` suffix |
| Distribution | pip / pipx / uvx | Standard Python, zero-install option |
| Monorepo handling | Scan from root, auto-detect | No config needed, just works |
| Auth model | API token stored in `~/.config/` | Standard pattern (gh, vercel, railway) |
| Dashboard push | POST JSON to `/api/v1/cli/push` | Only analysis results, no source code |
| Code sharing | Shared analysis engine | Same Cartographer for CLI and web |
| Database | Supabase (free tier) | More than enough for analysis JSON |
| Deployment | Vercel + Railway + Supabase | $0 total, production-grade |
| Docker | Only for Phase 5 sandbox | Not needed for web app or CLI |

---

## What Makes This a Winner

1. **Two input modes** — GitHub URL for public repos, CLI for local projects. Judges can test with anything.
2. **Professional developer tool** — `ev analyze .` feels like `ruff check .` or `pytest`. Not a toy web form.
3. **12-language support** — Python, JS, TS, PHP, Ruby, Go, Java, Rust, C, C++, C#, TSX. Real multi-language analysis.
4. **Grounded analysis** — Tree-sitter AST + dependency graphs + complexity metrics. Not LLM hallucination.
5. **AI-powered task generation** — 6 specialized Claude agents with structured handoffs.
6. **Provable quality** — Mutation testing proves tasks catch real bugs.
7. **Zero-config** — No setup files, no configuration. It just works.
8. **Production architecture** — Not a Jupyter notebook. Proper API, proper frontend, proper CLI.
9. **Free deployment** — $0 to run. Judges can try it themselves.
10. **Code never leaves the machine** — CLI mode is privacy-first. Enterprise-ready thinking.
