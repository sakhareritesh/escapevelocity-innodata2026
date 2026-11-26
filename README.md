# EscapeVelocity

### Autonomous Coding Task Factory

> Turn any real codebase into validated, testable coding tasks that fairly challenge AI coding systems — fully automated, end to end.

---

## What Is This?

EscapeVelocity is a **reusable task-generation pipeline** that ingests a working software repository and produces certified **task packages** — each containing:

- Clear, achievable requirements for a new feature
- A reference implementation that runs in the repo's stack
- Feature tests that verify the new behavior
- Regression tests that protect existing functionality
- Validation evidence proving everything works

Every task package is tagged to its starting repository version and follows a standardized interface.

## How It Works

```
Repository URL + Commit SHA
        │
        ▼
┌─────────────────────────────────────────────────────┐
│  1. CARTOGRAPHER  — AST parse, dependency graph,    │
│                     extension-point detection        │
│  2. ARCHITECT     — Rank extension points, select   │
│                     viable task candidates            │
│  3. SPECIFIER     — Generate clear, testable        │
│                     natural-language requirements     │
│  4. IMPLEMENTER   — Produce reference implementation │
│                     following repo conventions        │
│  5. TESTER        — Write feature + regression tests │
│  6. VALIDATOR     — Execute, mutation-test, certify  │
└─────────────────────────────────────────────────────┘
        │
        ▼
  Certified Task Package (JSON + files)
```

### The Six-Agent Pipeline

| Stage | Agent | What It Does | Powered By |
|-------|-------|-------------|------------|
| 1 | **Cartographer** | Parses AST, builds dependency/call graphs, detects extension points | tree-sitter + NetworkX |
| 2 | **Architect** | Ranks extension points, generates diverse task candidates | Claude API + MMR algorithm |
| 3 | **Specifier** | Writes clear requirements with testable acceptance criteria | Claude API + quality scoring |
| 4 | **Implementer** | Generates reference implementation matching repo conventions | Claude API + convention fingerprinting |
| 5 | **Tester** | Writes feature tests + regression tests | Claude API + sufficiency scoring |
| 6 | **Validator** | Runs 5-gate validation: build, tests, differential, mutation | Docker sandbox + mutmut |

### Five-Gate Validation

Every task must pass all five checks to be certified:

| Gate | What It Proves |
|------|---------------|
| **Build** | Repo + implementation compiles and runs |
| **Feature Tests** | Implementation satisfies requirements |
| **Regression Tests** | Existing behavior is preserved |
| **Differential** | Tests fail WITHOUT implementation (proves tests are meaningful) |
| **Mutation** | Tests catch injected bugs (kill rate ≥ 70%) |

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python, FastAPI, ARQ (async task queue) |
| **Frontend** | Next.js 14, TypeScript, Tailwind CSS, shadcn/ui |
| **Database** | Supabase (PostgreSQL + Storage + Realtime) |
| **Cache/Queue** | Redis |
| **Code Analysis** | tree-sitter (multi-language AST), NetworkX (graph algorithms) |
| **LLM** | Claude API (Anthropic) |
| **Sandbox** | Docker with gVisor runtime |
| **Test Quality** | mutmut (mutation testing) |

## Project Structure

```
escapevelocity/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI application
│   │   ├── config.py            # Environment configuration
│   │   ├── db.py                # Supabase client
│   │   ├── api/                 # REST endpoints
│   │   │   └── repositories.py  # Repo & snapshot management
│   │   ├── schemas/             # Pydantic models
│   │   ├── services/            # Business logic
│   │   │   └── repo_service.py  # Git clone, snapshot, upload
│   │   ├── analysis/            # Code analysis engine
│   │   │   ├── cartographer.py  # Stage 1 orchestrator
│   │   │   ├── parser.py        # tree-sitter AST parsing
│   │   │   ├── graphs.py        # Dependency + call graph (NetworkX)
│   │   │   ├── extension_points.py # Extension point detection + scoring
│   │   │   ├── conventions.py   # Convention fingerprinting
│   │   │   └── complexity.py    # Cyclomatic/cognitive complexity
│   │   ├── agents/              # LLM orchestration (Phase 4)
│   │   ├── pipeline/            # Pipeline orchestrator (Phase 4)
│   │   ├── sandbox/             # Docker execution (Phase 5)
│   │   ├── diversity/           # Task diversity algorithms
│   │   └── workers/             # ARQ background workers
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── app/                     # Next.js App Router pages
│   │   ├── page.tsx             # Dashboard
│   │   ├── repositories/       # Repo management UI
│   │   ├── pipelines/          # Pipeline monitoring
│   │   └── tasks/              # Task package browser
│   ├── components/ui/           # shadcn/ui components
│   └── lib/                     # API client, utilities
├── supabase/
│   └── migrations/
│       └── 001_initial_schema.sql
├── docker-compose.yml
└── BLUEPRINT.md                 # Full technical architecture
```

## Quick Start

### Prerequisites

- Python 3.12+
- Node.js 20+
- Git
- A [Supabase](https://supabase.com) project (free tier works)

### 1. Clone & Configure

```bash
git clone https://github.com/sakhareritesh/escapevelocity-innodata2026.git
cd escapevelocity-innodata2026
cp .env.example .env
# Edit .env with your Supabase keys and LLM provider API key
cp .env backend/.env
```

### 2. Supabase Setup

1. Open your Supabase project → **SQL Editor**
2. Paste `supabase/migrations/001_initial_schema.sql` → Run
3. Go to **Storage** → create buckets: `snapshots` and `artifacts`

### 3. Start Backend

```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 4. Start Frontend

```bash
cd frontend
npm install
npm run dev
```

### 5. Install CLI

```bash
cd cli
pip install -e .
```

### 6. Open

- Dashboard: http://localhost:3000
- API Docs: http://localhost:8000/docs

---

## CLI Usage

EscapeVelocity ships with a command-line tool (`ev`) that works on any local project — no server needed.

### Installation

```bash
cd cli
pip install -e .
```

After installation, the `ev` command is available globally. You can also run it without installing:

```bash
python -m escapevelocity.cli <command> [options]
```

### Commands

#### `ev analyze` — Analyze a Codebase

Runs the full Cartographer pipeline: AST parsing, dependency/call graphs, complexity analysis, convention fingerprinting, and extension point detection across 12 languages.

```bash
# Analyze the current directory
ev analyze .

# Or without installing
python -m escapevelocity.cli analyze .

# Analyze a specific project
ev analyze /path/to/project

# Output raw JSON
ev analyze . --json

# Show top 20 extension points
ev analyze . --top 20

# Include all git commits
ev analyze . --commits 0

# Push results to web dashboard
ev analyze . --push
```

**Options:**

| Flag | Short | Default | Description |
|------|-------|---------|-------------|
| `--json` | `-j` | `false` | Output raw JSON instead of formatted display |
| `--top` | `-t` | `15` | Number of top extension points to show |
| `--commits` | `-c` | `10` | Number of recent commits to show (0 = all) |
| `--name` | `-n` | dir name | Custom project name |
| `--push` | `-p` | `false` | Push results to the web dashboard |

#### `ev generate` — Generate Coding Tasks (LLM Pipeline)

Runs the full six-agent pipeline: Cartographer → Architect → MMR → Specifier → Quality Scorer → Implementer → Tester.

**Supports multiple LLM providers** — use whichever API key you have:

```bash
# Claude (default)
ev generate . --provider claude --api-key sk-ant-...

# Google Gemini (free tier)
ev generate . --provider gemini --api-key AIza...

# Groq (free tier)
ev generate . --provider groq --api-key gsk_...

# DeepSeek (cheapest paid)
ev generate . --provider deepseek --api-key sk-...

# OpenRouter (free models available)
ev generate . --provider openrouter --api-key sk-or-...

# Mix providers: Gemini for heavy agents, Groq for fast scoring
ev generate . --provider gemini --scorer-provider groq

# Or without installing
python -m escapevelocity.cli generate . --provider gemini
```

**Options:**

| Flag | Short | Default | Description |
|------|-------|---------|-------------|
| `--provider` | `-p` | `claude` | LLM provider: claude, gemini, groq, deepseek, openrouter |
| `--scorer-provider` | | same as `--provider` | Provider for scoring agents (can differ from main) |
| `--tasks` | `-t` | `5` | Number of coding tasks to generate |
| `--model` | `-m` | auto per provider | Model to use (sensible defaults per provider) |
| `--api-key` | `-k` | env/`.env` | API key for the selected provider |
| `--lambda` | `-l` | `0.6` | MMR diversity weight |
| `--output` | `-o` | none | Save task packages to a JSON file |
| `--json` | `-j` | `false` | Output raw JSON instead of formatted display |

**API key resolution order:** `--api-key` flag → `<PROVIDER>_API_KEY` env var → `.env` file in project directory.

**Provider defaults:**

| Provider | Main Model | Scorer Model | Env Var |
|----------|-----------|-------------|---------|
| `claude` | claude-sonnet-5-5 | claude-haiku-5-5 | `ANTHROPIC_API_KEY` |
| `gemini` | gemini-2.5-flash | gemini-2.5-flash | `GEMINI_API_KEY` |
| `groq` | llama-3.3-70b-versatile | llama-3.3-70b-versatile | `GROQ_API_KEY` |
| `deepseek` | deepseek-chat | deepseek-chat | `DEEPSEEK_API_KEY` |
| `openrouter` | auto | auto | `OPENROUTER_API_KEY` |

#### `ev version`

```bash
ev --version
```

### Example Workflow

```bash
# 1. Navigate to any project
cd my-project

# 2. Analyze the codebase (free, no API key needed)
ev analyze .

# 3a. Generate tasks with Claude (best quality)
export ANTHROPIC_API_KEY=sk-ant-...
ev generate . --tasks 3 --output task_packages.json

# 3b. Or generate tasks for FREE with Gemini
export GEMINI_API_KEY=AIza...
ev generate . --provider gemini --tasks 3 --output task_packages.json

# 3c. Or mix: Gemini for generation, Groq for fast scoring
export GEMINI_API_KEY=AIza...
export GROQ_API_KEY=gsk_...
ev generate . --provider gemini --scorer-provider groq --tasks 3

# 4. View the generated task packages
cat task_packages.json
```

## Key Algorithms

- **Extension Point Detection** — Graph-based scoring using betweenness centrality, coupling/cohesion metrics, and framework pattern matching on AST nodes
- **Maximal Marginal Relevance (MMR)** — Ensures generated tasks vary in behavior, rules, and interactions — not just names
- **Convention Fingerprinting** — Extracts naming style, import patterns, test framework, and docstring format so generated code matches the repo
- **Difficulty Calibration** — Multi-dimensional scoring: LOC, files touched, cyclomatic complexity delta, new API surface area
- **Differential Testing** — Proves tests detect missing behavior by running them without the implementation (SWE-bench methodology)
- **Mutation Testing** — Proves tests catch real bugs by injecting AST-level mutations and measuring kill rate

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/api/v1/repositories` | Register a repository |
| GET | `/api/v1/repositories` | List all repositories |
| GET | `/api/v1/repositories/{id}` | Repository detail with snapshots |
| DELETE | `/api/v1/repositories/{id}` | Delete a repository |
| POST | `/api/v1/repositories/{id}/snapshots` | Create snapshot at commit |
| GET | `/api/v1/snapshots/{id}` | Get snapshot details |
| POST | `/api/v1/analyses` | Run Cartographer analysis on a snapshot |
| GET | `/api/v1/analyses/{id}` | Get analysis results |

## What Makes This Stand Out

1. **Five-gate validation** — Mutation testing + differential testing proves task quality
2. **Grounded analysis** — AST parsing + dependency graphs, not just LLM guessing
3. **Multi-agent pipeline** — Six specialized agents with structured handoffs
4. **Meaningful variation** — MMR algorithm ensures behavioral diversity
5. **Convention-aware** — Generated code matches the actual repo's style
6. **SWE-bench lineage** — Execution-based validation methodology

## Team

Built for the **Innodata Escape Velocity Hackathon 2026** — Track 1: Coding Task Factory

## License

MIT
