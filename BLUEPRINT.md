# EscapeVelocity: Autonomous Coding Task Factory

> **Turn any real codebase into validated, testable coding tasks that fairly challenge AI coding systems — fully automated, end to end.**

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [System Architecture](#2-system-architecture)
3. [Tech Stack & Justifications](#3-tech-stack--justifications)
4. [Core Pipeline: The Six-Stage Engine](#4-core-pipeline-the-six-stage-engine)
5. [Algorithms Deep Dive](#5-algorithms-deep-dive)
6. [Database Design](#6-database-design)
7. [API Specification](#7-api-specification)
8. [Frontend Architecture](#8-frontend-architecture)
9. [Sandboxed Execution Engine](#9-sandboxed-execution-engine)
10. [Task Package Interface](#10-task-package-interface)
11. [Validation Framework](#11-validation-framework)
12. [Multi-Agent LLM Orchestration](#12-multi-agent-llm-orchestration)
13. [Project Structure](#13-project-structure)
14. [Implementation Roadmap](#14-implementation-roadmap)
15. [Demo Strategy](#15-demo-strategy)

---

## 1. Executive Summary

**EscapeVelocity** is a fully automated pipeline that ingests a working software repository and produces validated **task packages** — each containing clear requirements, a reference implementation, feature tests, and regression checks — suitable for benchmarking AI coding systems.

### What Makes This a Winner

| Dimension | Our Approach |
|-----------|-------------|
| **Automation** | Zero human curation. Repo in, validated task packages out. |
| **Grounded Analysis** | Tree-sitter AST + dependency graph + complexity metrics — not just LLM hallucination. |
| **Multi-Agent Pipeline** | Six specialized agents (Cartographer, Architect, Specifier, Implementer, Tester, Validator) with structured handoffs. |
| **Provable Quality** | Mutation testing proves tests catch bugs. Differential testing proves implementations are correct. |
| **Meaningful Variation** | Semantic embedding distance ensures tasks differ in behavior, not just names. |
| **SWE-bench Lineage** | Follows execution-based validation methodology from SWE-bench — the gold standard for AI coding evaluation. |

### Core Flow (30 seconds)

```
Repository URL + Commit SHA
        │
        ▼
┌─────────────────────────────────────────────────────────┐
│  STAGE 1: CARTOGRAPHER  —  AST parse, dependency graph, │
│           extension-point detection                      │
├─────────────────────────────────────────────────────────┤
│  STAGE 2: ARCHITECT  —  Rank extension points, select   │
│           viable task candidates                         │
├─────────────────────────────────────────────────────────┤
│  STAGE 3: SPECIFIER  —  Generate clear, testable        │
│           natural-language requirements                   │
├─────────────────────────────────────────────────────────┤
│  STAGE 4: IMPLEMENTER  —  Produce reference              │
│           implementation following repo conventions       │
├─────────────────────────────────────────────────────────┤
│  STAGE 5: TESTER  —  Write feature tests +               │
│           regression tests                                │
├─────────────────────────────────────────────────────────┤
│  STAGE 6: VALIDATOR  —  Execute, mutation-test,          │
│           package, and certify                            │
└─────────────────────────────────────────────────────────┘
        │
        ▼
  Certified Task Package (JSON + files)
```

---

## 2. System Architecture

### High-Level Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│                        NEXT.JS FRONTEND                          │
│  ┌──────────┐  ┌──────────────┐  ┌───────────┐  ┌────────────┐  │
│  │ Dashboard │  │ Pipeline View│  │  Task     │  │ Validation │  │
│  │          │  │ (Real-time)  │  │  Browser  │  │  Reports   │  │
│  └────┬─────┘  └──────┬───────┘  └─────┬─────┘  └─────┬──────┘  │
│       │               │ SSE            │              │          │
└───────┼───────────────┼────────────────┼──────────────┼──────────┘
        │               │                │              │
   ─────┴───────────────┴────────────────┴──────────────┴──────────
                            HTTPS / SSE
   ────────────────────────────────────────────────────────────────
        │
┌───────┴──────────────────────────────────────────────────────────┐
│                      FASTAPI GATEWAY                             │
│  ┌──────────┐  ┌──────────────┐  ┌──────────┐  ┌─────────────┐  │
│  │ REST API │  │  SSE Stream  │  │  Auth    │  │  Rate Limit │  │
│  └────┬─────┘  └──────┬───────┘  └──────────┘  └─────────────┘  │
└───────┼───────────────┼──────────────────────────────────────────┘
        │               │
   ─────┴───────────────┴─────────────────────────────────────────
                    INTERNAL MESSAGE BUS
   ───────────────────────────────────────────────────────────────
        │               │                │              │
┌───────┴───────┐ ┌─────┴──────┐ ┌──────┴──────┐ ┌────┴────────┐
│  TASK QUEUE   │ │  CODE      │ │  LLM        │ │  SANDBOX    │
│  (ARQ/Redis)  │ │  ANALYSIS  │ │  ORCHESTRATOR│ │  EXECUTOR   │
│               │ │  ENGINE    │ │  (Claude)   │ │  (Docker +  │
│  - Job sched. │ │            │ │             │ │   gVisor)   │
│  - Retry      │ │  - AST     │ │  - 6 agents │ │             │
│  - Priority   │ │  - Graphs  │ │  - Retries  │ │  - Isolated │
│  - Progress   │ │  - Metrics │ │  - Caching  │ │  - Timed    │
└───────────────┘ └────────────┘ └─────────────┘ └─────────────┘
        │               │                │              │
   ─────┴───────────────┴────────────────┴──────────────┴─────────
                         DATA LAYER
   ───────────────────────────────────────────────────────────────
   ┌────────────────┐  ┌──────────┐  ┌──────────────────────────┐
   │  PostgreSQL    │  │  Redis   │  │  Object Storage (MinIO)  │
   │  - Tasks       │  │  - Cache │  │  - Repo snapshots        │
   │  - Results     │  │  - Queue │  │  - Generated artifacts   │
   │  - Analyses    │  │  - SSE   │  │  - Execution logs        │
   └────────────────┘  └──────────┘  └──────────────────────────┘
```

### Design Principles

1. **Separation of concerns** — The API gateway never runs code analysis or LLM calls directly. Everything is dispatched through the task queue.
2. **Async-first** — Every I/O-bound operation (LLM calls, Docker exec, git clone) is async. No thread pools masquerading as async.
3. **Idempotent stages** — Every pipeline stage can be retried without side effects. State is checkpointed between stages.
4. **Observable** — Every stage emits progress events via Redis Pub/Sub → SSE to the frontend. Full audit trail in PostgreSQL.

---

## 3. Tech Stack & Justifications

### Backend

| Technology | Role | Why This Wins |
|-----------|------|---------------|
| **Python 3.12+** | Runtime | Richest ecosystem for code analysis (tree-sitter, ast, jedi). Type hints + Pydantic for correctness. |
| **FastAPI** | API Gateway | Native async/await. Pydantic v2 validation (50x faster than v1). Auto OpenAPI docs. SSE support via `sse-starlette`. |
| **ARQ** | Task Queue | Pure async (no Celery's thread overhead). Built on Redis. Job results, retries, cron built-in. Perfect for FastAPI's event loop. |
| **Uvicorn** | ASGI Server | HTTP/2 support. Workers scale horizontally. Production-proven. |

**Why ARQ over Celery:** Celery uses threads/processes and fights FastAPI's async model. ARQ is native async Python, shares the same event loop paradigm, and its Redis backend doubles as our cache and pub/sub layer. For a hackathon, fewer moving parts = fewer integration bugs.

### Database

| Technology | Role | Why This Wins |
|-----------|------|---------------|
| **PostgreSQL 16** | Primary store | JSONB for flexible task metadata. Full-text search for requirements. Advisory locks for concurrency. CTEs for complex validation queries. |
| **Redis 7** | Cache + Queue + Pub/Sub | ARQ job broker. SSE event bus. Analysis result caching. Sub-millisecond reads. |
| **MinIO** | Object storage | S3-compatible. Stores repo snapshots, generated code artifacts, execution logs. Runs locally in Docker. |

**Why PostgreSQL over MongoDB:** Task packages have strong relational structure (repo → snapshot → analysis → task → implementation → tests → results). PostgreSQL's JSONB gives schema flexibility where needed (LLM outputs, analysis metadata) without sacrificing JOIN performance for the relational core. ACID guarantees matter when pipeline stages update multiple tables.

### Code Analysis

| Technology | Role | Why This Wins |
|-----------|------|---------------|
| **tree-sitter** + **tree-sitter-language-pack** | Multi-language AST parsing | Supports 370+ languages with one API. Incremental parsing. Error-tolerant (partial files parse). Consistent node structure across languages. |
| **Python `ast` module** | Python-specific deep analysis | Native, zero-dependency. Full type annotation access. Pattern matching on AST nodes. |
| **NetworkX** | Graph algorithms | Dependency graph construction, cycle detection, centrality analysis, community detection for module clustering. |
| **Jedi** | Python semantic analysis | Cross-file reference resolution, type inference, call hierarchy. What tree-sitter can't do (semantic, not syntactic). |

### Sandboxed Execution

| Technology | Role | Why This Wins |
|-----------|------|---------------|
| **Docker SDK for Python** | Container orchestration | Programmatic container lifecycle. Image caching for fast warm starts. |
| **gVisor (runsc)** | Sandbox runtime | Application kernel intercepts syscalls — stronger isolation than shared-kernel Docker. Used by Google Cloud Run. |
| **Resource limits** | Safety | CPU (1 core), Memory (512MB), No network, Read-only root FS, 120s timeout. |

### Frontend

| Technology | Role | Why This Wins |
|-----------|------|---------------|
| **Next.js 15 (App Router)** | Framework | Server Components reduce bundle size. Streaming SSR for real-time pipeline view. File-based routing. |
| **shadcn/ui + Radix Primitives** | Component library | Copy-paste ownership (no version lock-in). Tailwind-native. Accessible by default. Looks polished with zero design effort. |
| **Monaco Editor** | Code display | VS Code's editor. Syntax highlighting, diff view, minimap. Shows generated implementations beautifully. |
| **TanStack Query v5** | Server state | Cache invalidation, optimistic updates, SSE integration. Mutations for pipeline triggers. |
| **Framer Motion** | Animation | Pipeline stage transitions. Progress indicators. Micro-interactions that make demos pop. |
| **Shiki** | Syntax highlighting | VS Code's highlighter. Accurate tokenization. 190+ languages. Dark/light themes. |

### LLM

| Technology | Role | Why This Wins |
|-----------|------|---------------|
| **Claude API (Sonnet 5.5)** | All generation stages | Best code generation quality. 200K context window handles large files. Tool use for structured outputs. Prompt caching reduces cost by 90% for repeated repo analysis. |

---

## 4. Core Pipeline: The Six-Stage Engine

### Stage 1: Cartographer (Repository Analysis)

**Input:** Repository URL + commit SHA
**Output:** `CodebaseMap` — structured representation of the entire repository

```python
@dataclass
class CodebaseMap:
    language_breakdown: dict[str, float]      # {"python": 0.72, "javascript": 0.28}
    modules: list[Module]                      # parsed modules with AST summaries
    dependency_graph: nx.DiGraph               # module → module edges
    call_graph: nx.DiGraph                     # function → function edges
    extension_points: list[ExtensionPoint]     # ranked viable insertion points
    patterns: CodebasePatterns                 # detected patterns (MVC, REST routes, etc.)
    complexity_map: dict[str, ComplexityScore] # per-file complexity metrics
    test_infrastructure: TestInfraInfo         # framework, conventions, coverage
```

**Algorithm — Extension Point Detection:**

```
1. Parse every file with tree-sitter → build per-file ASTs
2. Extract all:
   - Class definitions (especially those with abstract methods or interfaces)
   - Function/method signatures
   - Route handlers (Flask/Express/FastAPI decorators)
   - Event emitters/listeners
   - Database model definitions
   - Configuration registries (plugin systems)
3. Build dependency graph G = (V, E) where V = modules, E = imports
4. Build call graph CG = (V, E) where V = functions, E = calls
5. For each candidate node v in CG:
   - coupling(v) = in_degree(v) + out_degree(v) in G
   - cohesion(v) = internal_edges(module(v)) / total_edges(module(v))
   - testability(v) = 1.0 if module(v) has existing tests, else 0.5
   - complexity_budget(v) = 1.0 - normalize(cyclomatic_complexity(v))
   - score(v) = 0.3 * (1 - coupling(v)) + 0.25 * cohesion(v)
                + 0.25 * testability(v) + 0.2 * complexity_budget(v)
6. Rank by score. Top-K become extension point candidates.
```

**Why this scoring works:** Low coupling means changes are isolated. High cohesion means the module is well-organized and a new feature fits naturally. Testability ensures we can validate. Complexity budget ensures the area isn't already impenetrable.

---

### Stage 2: Architect (Task Candidate Selection)

**Input:** `CodebaseMap` + extension points
**Output:** `TaskCandidate[]` — ranked list of viable tasks with type labels

**Algorithm — Task Type Classification & Selection:**

```python
class TaskType(Enum):
    NEW_API_ENDPOINT = "new_api_endpoint"
    BUSINESS_RULE = "business_rule"
    DATA_MODEL_EXTENSION = "data_model_extension"
    INTEGRATION = "integration"
    UI_COMPONENT = "ui_component"
    CONFIGURATION = "configuration"
    MIDDLEWARE = "middleware"
    EVENT_HANDLER = "event_handler"
```

For each extension point, the Architect agent:

1. **Classifies** the extension point type based on AST context (route handler → NEW_API_ENDPOINT, model class → DATA_MODEL_EXTENSION, etc.)
2. **Generates** 2-3 candidate task ideas per extension point using Claude with the codebase context
3. **Filters** by feasibility constraints:
   - Estimated lines of code: 20–200 (not trivial, not epic)
   - Files to modify: 1–5 (scoped but non-trivial)
   - No external service dependencies (tasks must be self-contained)
   - Existing test infrastructure supports the test approach
4. **Diversifies** using the Maximal Marginal Relevance (MMR) algorithm:

```
MMR(task) = λ · relevance(task) - (1 - λ) · max(similarity(task, selected))

where:
  relevance(task) = feasibility_score × extension_point_score
  similarity(a, b) = cosine_similarity(embed(a.description), embed(b.description))
  λ = 0.6  (biases toward relevance but penalizes redundancy)
```

This ensures the final task set varies in **behavior, rules, and interactions** — not just names.

---

### Stage 3: Specifier (Requirement Generation)

**Input:** `TaskCandidate` + surrounding code context
**Output:** `TaskRequirements` — structured, unambiguous specification

**Structure of generated requirements:**

```python
@dataclass
class TaskRequirements:
    title: str                          # "Add discount code system with eligibility rules"
    description: str                     # 2-3 paragraph natural language description
    acceptance_criteria: list[str]       # Testable boolean criteria
    input_output_examples: list[IOExample]  # Concrete examples
    constraints: list[str]              # "Must not modify existing checkout flow"
    affected_files: list[str]           # Hint at scope
    difficulty: DifficultyLevel         # EASY / MEDIUM / HARD
    estimated_loc: int                  # Lines of code estimate
    tags: list[str]                     # ["api", "validation", "database"]
```

**Algorithm — Requirement Quality Scoring (LLM-as-Judge + Automated Checks):**

Each generated requirement is scored on five axes:

| Axis | Weight | Measurement |
|------|--------|-------------|
| **Clarity** | 0.25 | LLM judge: "Can a developer implement this without asking clarifying questions?" (1-5 scale) |
| **Testability** | 0.25 | Automated: Each acceptance criterion contains a measurable condition (regex: `must/should/returns/produces/rejects`) |
| **Completeness** | 0.20 | LLM judge: "Are edge cases, error conditions, and boundaries specified?" (1-5 scale) |
| **Scope** | 0.15 | Automated: Affected files count within [1, 5] range; LOC estimate within [20, 200] |
| **Non-ambiguity** | 0.15 | Automated: Absence of ambiguity markers (`maybe`, `possibly`, `etc.`, `as needed`, `appropriate`) |

Requirements scoring below 3.5/5.0 are regenerated with targeted feedback.

---

### Stage 4: Implementer (Reference Implementation)

**Input:** `TaskRequirements` + repo snapshot + `CodebaseMap`
**Output:** `ReferenceImplementation` — working code changes as a patch

**Algorithm — Convention-Aware Code Generation:**

```
1. CONTEXT ASSEMBLY:
   - Extract relevant source files from the CodebaseMap
   - Include existing tests as style examples
   - Include linter/formatter config (.eslintrc, pyproject.toml, etc.)
   - Build a "convention fingerprint":
     a. Naming convention (snake_case vs camelCase)
     b. Import style (absolute vs relative)
     c. Error handling pattern (exceptions vs result types)
     d. Docstring style (Google vs NumPy vs Sphinx)
     e. Test style (pytest vs unittest, fixtures vs setup/teardown)

2. GENERATION:
   - Prompt Claude with: requirements + convention fingerprint + relevant files
   - Request output as unified diff (git patch format)
   - Use structured output (tool_use) to enforce patch format

3. ITERATIVE REFINEMENT (max 3 rounds):
   - Apply patch to repo snapshot in sandbox
   - Run: lint check → type check → build → existing test suite
   - If any fail: feed errors back to Claude with the failing output
   - Re-generate patch addressing specific failures

4. OUTPUT:
   - Final patch file (unified diff)
   - List of modified/created files
   - Brief implementation notes
```

**Why iterative refinement matters:** First-pass LLM code generation has ~60-70% pass rate on complex tasks. Each refinement round with concrete error messages pushes this to ~85-95%. Three rounds is the sweet spot — beyond that, the model tends to oscillate.

---

### Stage 5: Tester (Test Generation)

**Input:** `TaskRequirements` + `ReferenceImplementation` + existing test suite
**Output:** `TestSuite` — feature tests + regression tests

**Two-pronged test generation:**

#### Feature Tests (Positive Validation)
Tests that verify the new feature works as specified:

```
For each acceptance criterion in requirements:
  1. Generate 1-2 test cases that directly verify the criterion
  2. Generate 1 edge case test per criterion
  3. Generate 1 negative test (invalid input, boundary violation)

Structural requirements:
  - Each test is independent (no shared mutable state)
  - Tests use the repo's existing test framework and conventions
  - Tests include descriptive names mapping to acceptance criteria
  - Setup/teardown follows existing patterns
```

#### Regression Tests (Negative Validation)
Tests that verify existing functionality isn't broken:

```
1. Identify all functions/methods called by the reference implementation
2. For each called function that has NO existing test coverage:
   a. Generate a test capturing its current behavior
   b. Use the function's docstring + call sites as specification
3. For each modified file:
   a. If existing tests exist → run them (they become regression tests)
   b. If no tests exist → generate behavioral tests for public API
```

**Algorithm — Test Sufficiency Scoring:**

```
sufficiency = (
    0.35 * criterion_coverage     # % of acceptance criteria with ≥1 test
  + 0.25 * branch_coverage        # % of new code branches covered
  + 0.20 * negative_test_ratio    # negative tests / total tests (target: 0.2-0.4)
  + 0.20 * independence_score     # 1.0 if all tests pass independently
)

Target: sufficiency ≥ 0.85
```

---

### Stage 6: Validator (Execution & Certification)

**Input:** All artifacts from stages 1-5
**Output:** `ValidationReport` + certified `TaskPackage`

**Validation Matrix — All Five Checks Must Pass:**

| # | Check | What It Proves | How |
|---|-------|---------------|-----|
| 1 | **Build check** | Repo + implementation compiles/runs | `docker exec: build command` |
| 2 | **Feature tests pass** | Implementation satisfies requirements | `docker exec: test runner on feature tests` |
| 3 | **Regression tests pass** | Existing behavior is preserved | `docker exec: test runner on regression tests + existing tests` |
| 4 | **Feature tests fail without implementation** | Tests actually detect missing behavior | Revert patch → run feature tests → expect failures |
| 5 | **Mutation testing** | Tests catch bugs, not just happy paths | `mutmut` on implementation code → mutation kill rate ≥ 70% |

**Check 4 is critical.** Without it, you can't prove the tests are meaningful. A test that passes with AND without the implementation is worthless. This is the **differential testing** principle from SWE-bench's methodology.

**Check 5 uses mutation testing:**

```
1. Apply reference implementation to repo
2. Run mutmut on the newly added/modified code only:
   mutmut run --paths-to-mutate=<changed_files> --tests-dir=<generated_tests>
3. Collect results:
   - killed mutants: tests caught the mutation (good)
   - survived mutants: tests missed the mutation (bad)
   - mutation_kill_rate = killed / (killed + survived)
4. Require mutation_kill_rate ≥ 0.70 (70%)
5. If below threshold: feed surviving mutants back to Tester agent
   for targeted test generation (max 2 refinement rounds)
```

---

## 5. Algorithms Deep Dive

### 5.1 Extension Point Detection (Graph-Based)

The core insight: good extension points are **seams** in the code — places where new behavior can be inserted with minimal disruption to existing code.

```python
def detect_extension_points(
    dependency_graph: nx.DiGraph,
    call_graph: nx.DiGraph,
    ast_nodes: dict[str, list[ASTNode]],
) -> list[ExtensionPoint]:
    candidates = []

    for module in dependency_graph.nodes:
        for node in ast_nodes[module]:
            if is_extensible(node):  # class, function, route handler, etc.
                ep = ExtensionPoint(
                    file=module,
                    node=node,
                    type=classify_extension_type(node),

                    # Graph metrics
                    afferent_coupling=dependency_graph.in_degree(module),
                    efferent_coupling=dependency_graph.out_degree(module),
                    betweenness=nx.betweenness_centrality(dependency_graph)[module],

                    # Code metrics
                    cyclomatic_complexity=compute_cyclomatic(node),
                    cognitive_complexity=compute_cognitive(node),
                    loc=count_lines(node),

                    # Context
                    has_tests=check_test_exists(module, ast_nodes),
                    has_docstring=node.docstring is not None,
                    num_dependents=call_graph.in_degree(node.qualified_name),
                )
                ep.score = compute_extension_score(ep)
                candidates.append(ep)

    # Sort by score, then diversify by type
    candidates.sort(key=lambda ep: ep.score, reverse=True)
    return diversify_by_type(candidates, min_per_type=1)
```

**Scoring formula:**

```
score(ep) = w1 * isolation(ep) + w2 * testability(ep) + w3 * complexity_budget(ep)
            + w4 * pattern_bonus(ep)

where:
  isolation = 1 - normalize(afferent_coupling + efferent_coupling)
  testability = 1.0 if has_tests else 0.4
  complexity_budget = sigmoid(50 - cyclomatic_complexity) # sweet spot: 5-50 CC
  pattern_bonus = 0.3 if is_route_handler else
                  0.2 if is_model_class else
                  0.1 if is_event_handler else 0.0

weights: w1=0.30, w2=0.25, w3=0.25, w4=0.20
```

### 5.2 Maximal Marginal Relevance (MMR) for Task Diversity

**Problem:** Naive top-K selection produces similar tasks (all API endpoints, or all model extensions).

**Solution:** MMR balances relevance (task quality) with diversity (task difference).

```python
def select_diverse_tasks(
    candidates: list[TaskCandidate],
    k: int,
    lambda_param: float = 0.6,
) -> list[TaskCandidate]:
    """Select k tasks maximizing quality and diversity."""
    embeddings = embed_batch([c.description for c in candidates])
    selected = []
    remaining = list(range(len(candidates)))

    for _ in range(k):
        best_idx, best_score = -1, -float('inf')

        for i in remaining:
            relevance = candidates[i].feasibility_score
            if selected:
                max_sim = max(
                    cosine_similarity(embeddings[i], embeddings[j])
                    for j in selected
                )
            else:
                max_sim = 0.0

            mmr = lambda_param * relevance - (1 - lambda_param) * max_sim
            if mmr > best_score:
                best_score = mmr
                best_idx = i

        selected.append(best_idx)
        remaining.remove(best_idx)

    return [candidates[i] for i in selected]
```

**Why λ = 0.6:** Empirically, this gives ~70% weight to task quality and ~40% penalty for similarity. Lower λ produces more diverse but potentially lower-quality tasks. Higher λ collapses back to top-K.

### 5.3 Difficulty Calibration Model

Tasks are calibrated on a multi-dimensional difficulty score:

```python
def calibrate_difficulty(task: TaskCandidate, codemap: CodebaseMap) -> DifficultyScore:
    features = {
        "estimated_loc": task.estimated_loc,
        "files_to_modify": len(task.affected_files),
        "new_api_surface": count_new_public_methods(task),
        "cross_module_changes": count_cross_module_deps(task, codemap),
        "requires_new_test_patterns": not has_similar_test(task, codemap),
        "cyclomatic_delta": estimate_complexity_increase(task),
        "uses_unfamiliar_patterns": detect_novel_patterns(task, codemap),
    }

    # Weighted sum with empirically tuned weights
    raw = (
        0.20 * normalize(features["estimated_loc"], 10, 300)
        + 0.20 * normalize(features["files_to_modify"], 1, 10)
        + 0.15 * normalize(features["new_api_surface"], 0, 10)
        + 0.15 * normalize(features["cross_module_changes"], 0, 5)
        + 0.10 * float(features["requires_new_test_patterns"])
        + 0.10 * normalize(features["cyclomatic_delta"], 0, 20)
        + 0.10 * float(features["uses_unfamiliar_patterns"])
    )

    if raw < 0.33:
        return DifficultyScore(level="EASY", raw=raw)
    elif raw < 0.66:
        return DifficultyScore(level="MEDIUM", raw=raw)
    else:
        return DifficultyScore(level="HARD", raw=raw)
```

### 5.4 Convention Fingerprinting

Ensures generated code matches the repo's style — critical for realistic tasks:

```python
@dataclass
class ConventionFingerprint:
    naming: Literal["snake_case", "camelCase", "PascalCase"]
    import_style: Literal["absolute", "relative", "mixed"]
    error_handling: Literal["exceptions", "result_types", "error_codes"]
    string_style: Literal["single_quotes", "double_quotes", "mixed"]
    docstring_style: Literal["google", "numpy", "sphinx", "none"]
    test_framework: str                # "pytest", "unittest", "jest", "mocha"
    test_style: Literal["fixtures", "setup_teardown", "inline"]
    indent: Literal["spaces_2", "spaces_4", "tabs"]
    max_line_length: int
    type_annotations: bool
    trailing_commas: bool

def extract_conventions(ast_nodes: dict, config_files: dict) -> ConventionFingerprint:
    """Analyze AST nodes and config files to extract coding conventions."""
    # 1. Check formatter configs (.prettierrc, pyproject.toml [tool.black], .eslintrc)
    # 2. Statistical analysis of AST nodes for naming patterns
    # 3. Sample function signatures for type annotation usage
    # 4. Count string quote styles across all string literals
    # 5. Detect test framework from imports and config
    ...
```

---

## 6. Database Design

### PostgreSQL Schema

```sql
-- Core entities
CREATE TABLE repositories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url TEXT NOT NULL,
    name TEXT NOT NULL,
    default_branch TEXT DEFAULT 'main',
    languages JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE repo_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    repository_id UUID REFERENCES repositories(id) ON DELETE CASCADE,
    commit_sha VARCHAR(40) NOT NULL,
    branch TEXT,
    snapshot_path TEXT,                        -- MinIO path to archived snapshot
    metadata JSONB DEFAULT '{}',              -- size, file count, etc.
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(repository_id, commit_sha)
);

CREATE TABLE code_analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id UUID REFERENCES repo_snapshots(id) ON DELETE CASCADE,
    status VARCHAR(20) DEFAULT 'pending',     -- pending, running, completed, failed
    language_breakdown JSONB,
    dependency_graph JSONB,                   -- serialized NetworkX graph
    extension_points JSONB,                   -- ranked list
    conventions JSONB,                        -- ConventionFingerprint
    complexity_map JSONB,
    test_infrastructure JSONB,
    duration_ms INTEGER,
    created_at TIMESTAMPTZ DEFAULT now(),
    completed_at TIMESTAMPTZ
);

-- Task generation
CREATE TABLE task_packages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    analysis_id UUID REFERENCES code_analyses(id) ON DELETE CASCADE,
    snapshot_id UUID REFERENCES repo_snapshots(id),
    status VARCHAR(20) DEFAULT 'generating', -- generating, validating, certified, failed
    task_type VARCHAR(50) NOT NULL,           -- from TaskType enum
    difficulty VARCHAR(10),                    -- EASY, MEDIUM, HARD
    difficulty_raw FLOAT,

    -- Requirements
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    acceptance_criteria JSONB NOT NULL,        -- list of strings
    input_output_examples JSONB,
    constraints JSONB,
    affected_files JSONB,
    estimated_loc INTEGER,
    tags JSONB DEFAULT '[]',

    -- Quality scores
    requirement_quality_score FLOAT,
    clarity_score FLOAT,
    testability_score FLOAT,
    completeness_score FLOAT,

    -- Metadata
    generation_config JSONB,                  -- LLM params, prompts used
    created_at TIMESTAMPTZ DEFAULT now(),
    certified_at TIMESTAMPTZ
);

CREATE TABLE reference_implementations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID REFERENCES task_packages(id) ON DELETE CASCADE,
    patch_content TEXT NOT NULL,              -- unified diff
    modified_files JSONB NOT NULL,           -- list of file paths
    implementation_notes TEXT,
    refinement_rounds INTEGER DEFAULT 0,
    lint_pass BOOLEAN,
    typecheck_pass BOOLEAN,
    build_pass BOOLEAN,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE test_suites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID REFERENCES task_packages(id) ON DELETE CASCADE,
    feature_tests TEXT NOT NULL,              -- test file content
    regression_tests TEXT,                    -- additional regression test content
    feature_test_count INTEGER,
    regression_test_count INTEGER,
    sufficiency_score FLOAT,
    criterion_coverage FLOAT,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE validation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID REFERENCES task_packages(id) ON DELETE CASCADE,
    implementation_id UUID REFERENCES reference_implementations(id),
    test_suite_id UUID REFERENCES test_suites(id),

    -- Five validation checks
    build_pass BOOLEAN,
    build_output TEXT,
    feature_tests_pass BOOLEAN,
    feature_tests_output TEXT,
    regression_tests_pass BOOLEAN,
    regression_tests_output TEXT,
    differential_pass BOOLEAN,               -- feature tests fail without impl
    differential_output TEXT,
    mutation_kill_rate FLOAT,
    mutation_details JSONB,                  -- per-mutant results
    mutation_pass BOOLEAN,                   -- kill_rate >= 0.70

    -- Aggregate
    all_checks_pass BOOLEAN GENERATED ALWAYS AS (
        build_pass AND feature_tests_pass AND regression_tests_pass
        AND differential_pass AND mutation_pass
    ) STORED,

    duration_ms INTEGER,
    sandbox_image TEXT,                       -- Docker image used
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Pipeline orchestration
CREATE TABLE pipeline_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id UUID REFERENCES repo_snapshots(id),
    status VARCHAR(20) DEFAULT 'queued',     -- queued, running, completed, failed
    current_stage VARCHAR(30),                -- cartographer, architect, etc.
    config JSONB,                             -- number of tasks, difficulty range, etc.
    progress JSONB DEFAULT '{}',             -- per-stage progress
    error TEXT,
    created_at TIMESTAMPTZ DEFAULT now(),
    completed_at TIMESTAMPTZ
);

-- Indexes
CREATE INDEX idx_task_packages_analysis ON task_packages(analysis_id);
CREATE INDEX idx_task_packages_status ON task_packages(status);
CREATE INDEX idx_validation_runs_task ON validation_runs(task_id);
CREATE INDEX idx_pipeline_runs_status ON pipeline_runs(status);
CREATE INDEX idx_repo_snapshots_repo ON repo_snapshots(repository_id);
```

### Redis Key Schema

```
# Task queue (ARQ)
arq:queue:default          # default job queue
arq:queue:analysis         # code analysis jobs (CPU-heavy)
arq:queue:llm              # LLM API call jobs
arq:queue:sandbox          # Docker execution jobs

# Real-time events (Pub/Sub)
events:pipeline:{run_id}   # pipeline progress events
events:stage:{run_id}:{stage}  # per-stage detailed events

# Caching
cache:analysis:{snapshot_id}       # cached code analysis results
cache:conventions:{snapshot_id}    # cached convention fingerprint
cache:embeddings:{hash}            # cached text embeddings

# Rate limiting
ratelimit:llm:{api_key}   # LLM API rate limiting
```

---

## 7. API Specification

### Core Endpoints

```yaml
# Repository Management
POST   /api/v1/repositories              # Register a repository
GET    /api/v1/repositories              # List repositories
GET    /api/v1/repositories/{id}         # Get repository details
POST   /api/v1/repositories/{id}/snapshots  # Create snapshot at commit

# Pipeline Execution
POST   /api/v1/pipelines                 # Start task generation pipeline
GET    /api/v1/pipelines/{id}            # Get pipeline status
GET    /api/v1/pipelines/{id}/events     # SSE stream of pipeline events
POST   /api/v1/pipelines/{id}/cancel     # Cancel running pipeline

# Task Packages
GET    /api/v1/tasks                     # List generated task packages
GET    /api/v1/tasks/{id}               # Get full task package
GET    /api/v1/tasks/{id}/download       # Download as JSON bundle
GET    /api/v1/tasks/{id}/patch          # Get reference implementation patch
GET    /api/v1/tasks/{id}/tests          # Get generated tests
GET    /api/v1/tasks/{id}/validation     # Get validation report

# Code Analysis
GET    /api/v1/analyses/{id}            # Get code analysis results
GET    /api/v1/analyses/{id}/graph       # Get dependency graph (D3 format)
GET    /api/v1/analyses/{id}/extensions  # Get extension points

# Validation
POST   /api/v1/tasks/{id}/validate      # Re-run validation
GET    /api/v1/tasks/{id}/mutations      # Get mutation testing details

# Batch & Export
POST   /api/v1/tasks/batch/export        # Export multiple tasks as benchmark suite
GET    /api/v1/tasks/batch/stats          # Aggregate statistics across tasks
```

### SSE Event Stream Schema

```typescript
// Pipeline progress events
interface PipelineEvent {
  type: "stage_start" | "stage_progress" | "stage_complete" | "stage_error" | "pipeline_complete";
  pipeline_id: string;
  stage: "cartographer" | "architect" | "specifier" | "implementer" | "tester" | "validator";
  progress: number;          // 0.0 - 1.0
  message: string;           // human-readable status
  data?: Record<string, any>; // stage-specific data
  timestamp: string;         // ISO 8601
}
```

### Request/Response Examples

**Start Pipeline:**
```json
POST /api/v1/pipelines
{
  "repository_id": "550e8400-e29b-41d4-a716-446655440000",
  "commit_sha": "a1b2c3d4e5f6",
  "config": {
    "num_tasks": 5,
    "difficulty_range": ["EASY", "MEDIUM", "HARD"],
    "task_types": ["new_api_endpoint", "business_rule", "data_model_extension"],
    "diversity_lambda": 0.6,
    "mutation_threshold": 0.70,
    "max_refinement_rounds": 3
  }
}
```

**Task Package Response:**
```json
{
  "id": "task_abc123",
  "repository": "https://github.com/org/shopping-cart",
  "commit_sha": "a1b2c3d4e5f6",
  "status": "certified",
  "task_type": "business_rule",
  "difficulty": "MEDIUM",
  "title": "Add discount code system with eligibility rules",
  "description": "Implement a discount code system that supports percentage and fixed-amount discounts with configurable eligibility rules based on minimum spending thresholds, customer membership tier, and product category restrictions.",
  "acceptance_criteria": [
    "POST /api/discounts creates a new discount code with type (percentage|fixed), value, and eligibility rules",
    "GET /api/cart/apply-discount?code=XXX applies valid discount and returns updated cart total",
    "Percentage discounts cap at the pre-discount cart total",
    "Fixed-amount discounts cannot reduce total below zero",
    "Discount codes with spending thresholds reject carts below the minimum",
    "Expired discount codes return 410 Gone with clear error message",
    "Each discount code has a configurable usage limit"
  ],
  "validation": {
    "build_pass": true,
    "feature_tests_pass": true,
    "regression_tests_pass": true,
    "differential_pass": true,
    "mutation_kill_rate": 0.82,
    "mutation_pass": true,
    "all_checks_pass": true
  },
  "artifacts": {
    "patch": "/api/v1/tasks/task_abc123/patch",
    "feature_tests": "/api/v1/tasks/task_abc123/tests?type=feature",
    "regression_tests": "/api/v1/tasks/task_abc123/tests?type=regression"
  }
}
```

---

## 8. Frontend Architecture

### App Router Structure

```
app/
├── layout.tsx                    # Root layout with sidebar nav
├── page.tsx                      # Dashboard — overview stats, recent runs
├── repositories/
│   ├── page.tsx                  # Repository list
│   └── [id]/
│       ├── page.tsx              # Repository detail + snapshots
│       └── analyses/[analysisId]/
│           └── page.tsx          # Code analysis visualization
├── pipelines/
│   ├── page.tsx                  # Pipeline runs list
│   ├── new/
│   │   └── page.tsx              # Configure & launch pipeline
│   └── [id]/
│       └── page.tsx              # Real-time pipeline view (hero page)
├── tasks/
│   ├── page.tsx                  # Task package browser
│   └── [id]/
│       ├── page.tsx              # Full task package viewer
│       ├── implementation/
│       │   └── page.tsx          # Monaco diff viewer
│       ├── tests/
│       │   └── page.tsx          # Test viewer + results
│       └── validation/
│           └── page.tsx          # Validation report
└── export/
    └── page.tsx                  # Batch export interface
```

### Key UI Components

#### 1. Pipeline Live View (The Hero Demo Component)

```
┌─────────────────────────────────────────────────────────────────┐
│  Pipeline Run #42 — flask-shopping-cart @ a1b2c3d              │
│  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━░░░░░░░░  72%            │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ✅ Cartographer     ✅ Architect     ✅ Specifier              │
│  ├─ 47 files parsed  ├─ 12 ext pts   ├─ 5 tasks               │
│  ├─ 3 languages      ├─ 8 candidates │  scored                 │
│  └─ 23 ext points    └─ 5 selected   └─ avg 4.2/5             │
│                                                                 │
│  🔄 Implementer      ⏳ Tester        ⏳ Validator              │
│  ├─ Task 3/5         │  waiting       │  waiting               │
│  ├─ Refinement: 1/3  │                │                         │
│  └─ lint ✅ types ✅  │                │                         │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  Live Log:                                                      │
│  14:23:05  [Implementer] Generating patch for "Add discount    │
│            code system" — applying to repo snapshot...          │
│  14:23:12  [Implementer] Lint check passed ✅                   │
│  14:23:15  [Implementer] Type check passed ✅                   │
│  14:23:18  [Implementer] Build check passed ✅                  │
│  14:23:19  [Implementer] Task 3/5 complete. Moving to task 4.  │
└─────────────────────────────────────────────────────────────────┘
```

#### 2. Task Package Viewer (Monaco-Powered)

```
┌──────────────────────────────────────────────────────────────────┐
│  📋 Add Discount Code System    [MEDIUM]    [certified ✅]       │
├──────────────┬───────────────────────────────────────────────────┤
│              │                                                    │
│  📝 Require. │  ## Acceptance Criteria                            │
│  💻 Impl.    │                                                    │
│  🧪 Tests    │  ✅ POST /api/discounts creates a new discount    │
│  ✓ Valid.    │     code with type, value, and eligibility rules  │
│              │  ✅ GET /api/cart/apply-discount?code=XXX applies  │
│              │     valid discount and returns updated cart total  │
│  Scores:     │  ✅ Percentage discounts cap at pre-discount total │
│  Clarity 4.5 │  ✅ Fixed-amount discounts cannot go below zero   │
│  Tests  4.2  │  ✅ Spending thresholds reject carts below min    │
│  Compl. 4.0  │  ✅ Expired codes return 410 Gone                 │
│  Scope  4.3  │  ✅ Configurable usage limit per code             │
│              │                                                    │
│  Mutation:   │  ## Implementation Diff                            │
│  82% killed  │  [Monaco Editor — unified diff view]              │
│              │                                                    │
├──────────────┴───────────────────────────────────────────────────┤
│  Validation: build ✅  feature ✅  regression ✅  diff ✅  mut ✅ │
└──────────────────────────────────────────────────────────────────┘
```

### Frontend Tech Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| State mgmt | **TanStack Query** | Server-state-first. Auto-refetch on focus. SSE integration via `queryClient.setQueryData`. No Redux boilerplate. |
| Styling | **Tailwind CSS** | shadcn/ui requirement. Utility-first = fast iteration for hackathon. |
| Charts | **Recharts** | Complexity distribution, mutation kill rates, pipeline timing. Built on D3 but React-native. |
| Code viewer | **Monaco Editor** (`@monaco-editor/react`) | Diff view for patches. Syntax highlighting for 50+ languages. IntelliSense-quality rendering. |
| Graph viz | **ReactFlow** | Dependency graph visualization. Interactive nodes. Zoom/pan. |
| Forms | **React Hook Form + Zod** | Pipeline configuration form with validation matching API schema. |

---

## 9. Sandboxed Execution Engine

### Architecture

```
┌─────────────────────────────────────────────────┐
│                SANDBOX MANAGER                   │
│                                                  │
│  ┌──────────────────────────────────────────┐   │
│  │  Image Builder                            │   │
│  │  - Builds per-repo Docker images          │   │
│  │  - Caches layers for fast rebuilds        │   │
│  │  - Installs repo dependencies             │   │
│  └──────────────────────────────────────────┘   │
│                                                  │
│  ┌──────────────────────────────────────────┐   │
│  │  Container Pool                           │   │
│  │  - Pre-warm containers for common stacks  │   │
│  │  - gVisor runtime for isolation           │   │
│  │  - Resource limits enforced               │   │
│  └──────────────────────────────────────────┘   │
│                                                  │
│  ┌──────────────────────────────────────────┐   │
│  │  Execution Controller                     │   │
│  │  - Apply patch → run command → collect    │   │
│  │  - Timeout enforcement (120s hard limit)  │   │
│  │  - stdout/stderr capture                  │   │
│  │  - Exit code → result mapping             │   │
│  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
```

### Container Security Profile

```python
SANDBOX_CONFIG = {
    "runtime": "runsc",                  # gVisor
    "network_disabled": True,            # no network access
    "read_only": True,                   # read-only root filesystem
    "mem_limit": "512m",                 # 512MB memory cap
    "nano_cpus": 1_000_000_000,          # 1 CPU core
    "pids_limit": 256,                   # prevent fork bombs
    "cap_drop": ["ALL"],                 # drop all Linux capabilities
    "security_opt": ["no-new-privileges"],
    "tmpfs": {"/tmp": "size=100m"},      # writable /tmp with size limit
    "environment": {
        "HOME": "/tmp",
        "PYTHONDONTWRITEBYTECODE": "1",
    },
}
```

### Execution Flow

```python
async def execute_in_sandbox(
    snapshot_path: str,
    patch: str | None,
    command: str,
    timeout: int = 120,
) -> ExecutionResult:
    """Run a command in an isolated container."""
    image = await get_or_build_image(snapshot_path)

    container = await docker.containers.create(
        image=image,
        command=["sh", "-c", command],
        **SANDBOX_CONFIG,
    )

    try:
        await container.start()

        # Apply patch if provided
        if patch:
            await container.exec_run(
                ["git", "apply", "--stat", "/tmp/patch.diff"],
            )

        # Wait with timeout
        result = await asyncio.wait_for(
            container.wait(),
            timeout=timeout,
        )

        stdout = await container.logs(stdout=True, stderr=False)
        stderr = await container.logs(stdout=False, stderr=True)

        return ExecutionResult(
            exit_code=result["StatusCode"],
            stdout=stdout.decode(),
            stderr=stderr.decode(),
            timed_out=False,
        )
    except asyncio.TimeoutError:
        await container.kill()
        return ExecutionResult(exit_code=-1, timed_out=True)
    finally:
        await container.remove(force=True)
```

---

## 10. Task Package Interface

### Output Schema (JSON)

Every task package conforms to this interface — the deliverable that AI coding systems consume:

```json
{
  "$schema": "https://escapevelocity.dev/schemas/task-package-v1.json",
  "version": "1.0.0",
  "metadata": {
    "id": "ev-task-550e8400",
    "generated_at": "2026-11-15T14:30:00Z",
    "generator": "escapevelocity@1.0.0",
    "pipeline_run_id": "run-123456"
  },
  "repository": {
    "url": "https://github.com/example/shopping-cart",
    "commit_sha": "a1b2c3d4e5f67890abcdef1234567890abcdef12",
    "branch": "main",
    "primary_language": "python",
    "framework": "flask"
  },
  "task": {
    "title": "Add discount code system with eligibility rules",
    "description": "...",
    "type": "business_rule",
    "difficulty": "MEDIUM",
    "difficulty_score": 0.52,
    "estimated_loc": 120,
    "tags": ["api", "validation", "database", "business-logic"],
    "acceptance_criteria": [
      "POST /api/discounts creates a new discount code...",
      "..."
    ],
    "input_output_examples": [
      {
        "description": "Apply a 20% discount to a $100 cart",
        "input": {"endpoint": "GET /api/cart/apply-discount?code=SAVE20", "cart_total": 100.00},
        "expected_output": {"discounted_total": 80.00, "discount_applied": true}
      }
    ],
    "constraints": [
      "Must not modify existing checkout endpoint behavior",
      "Must use the existing database session pattern"
    ]
  },
  "artifacts": {
    "reference_implementation": {
      "format": "unified_diff",
      "patch": "--- a/app/routes/discount.py\n+++ b/app/routes/discount.py\n...",
      "modified_files": ["app/routes/discount.py", "app/models/discount.py", "app/routes/__init__.py"],
      "created_files": ["app/routes/discount.py", "app/models/discount.py"]
    },
    "tests": {
      "feature_tests": {
        "file": "tests/test_discount.py",
        "content": "...",
        "test_count": 12
      },
      "regression_tests": {
        "file": "tests/test_regression_discount.py",
        "content": "...",
        "test_count": 8
      }
    }
  },
  "validation": {
    "build": {"pass": true, "duration_ms": 2340},
    "feature_tests": {"pass": true, "passed": 12, "failed": 0, "duration_ms": 5670},
    "regression_tests": {"pass": true, "passed": 8, "failed": 0, "duration_ms": 3210},
    "differential": {"pass": true, "tests_that_failed_without_impl": 11, "total_feature_tests": 12},
    "mutation": {"pass": true, "kill_rate": 0.82, "killed": 23, "survived": 5, "timeout": 2, "total": 30}
  }
}
```

---

## 11. Validation Framework

### The Five-Gate Certification Process

```
                    ┌──────────────┐
                    │  Task Package │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
              ┌─────│  GATE 1:     │
              │     │  Build Check │──── FAIL → Refine implementation
              │     └──────┬───────┘
              │            │ PASS
              │     ┌──────▼───────┐
              │     │  GATE 2:     │
              │     │  Feature     │──── FAIL → Refine implementation
              │     │  Tests Pass  │
              │     └──────┬───────┘
              │            │ PASS
              │     ┌──────▼───────┐
         Max 3│     │  GATE 3:     │
         retries    │  Regression  │──── FAIL → Fix implementation
              │     │  Tests Pass  │           (it broke something)
              │     └──────┬───────┘
              │            │ PASS
              │     ┌──────▼───────┐
              │     │  GATE 4:     │
              │     │  Differential│──── FAIL → Tests are trivial,
              │     │  (tests fail │           regenerate tests
              │     │  w/o impl)  │
              │     └──────┬───────┘
              │            │ PASS
              │     ┌──────▼───────┐
              └─────│  GATE 5:     │
                    │  Mutation    │──── FAIL → Add targeted tests
                    │  Kill ≥ 70% │           for surviving mutants
                    └──────┬───────┘
                           │ PASS
                    ┌──────▼───────┐
                    │  CERTIFIED ✅ │
                    └──────────────┘
```

### Differential Testing (Gate 4) — The Critical Check

This is what separates a rigorous benchmark from a toy:

```python
async def differential_validation(
    snapshot: RepoSnapshot,
    patch: str,
    feature_tests: str,
) -> DifferentialResult:
    """Prove tests detect the absence of the implementation."""

    # Step 1: Run feature tests WITH implementation
    with_impl = await execute_in_sandbox(
        snapshot_path=snapshot.path,
        patch=patch,
        command=f"pytest {feature_tests} -v --tb=short",
    )
    assert with_impl.exit_code == 0, "Feature tests should pass with implementation"

    # Step 2: Run feature tests WITHOUT implementation
    without_impl = await execute_in_sandbox(
        snapshot_path=snapshot.path,
        patch=None,  # no patch applied
        command=f"pytest {feature_tests} -v --tb=short",
    )

    # Step 3: Analyze which tests failed
    failed_tests = parse_pytest_failures(without_impl.stderr)
    total_tests = parse_pytest_total(with_impl.stdout)

    # At least 80% of feature tests must fail without the implementation
    failure_rate = len(failed_tests) / total_tests if total_tests > 0 else 0

    return DifferentialResult(
        passed=failure_rate >= 0.80,
        tests_failed_without_impl=len(failed_tests),
        total_feature_tests=total_tests,
        failure_rate=failure_rate,
    )
```

### Mutation Testing (Gate 5) — Proving Test Quality

```python
async def mutation_validation(
    snapshot: RepoSnapshot,
    patch: str,
    feature_tests: str,
    modified_files: list[str],
) -> MutationResult:
    """Prove tests catch real bugs via mutation testing."""

    result = await execute_in_sandbox(
        snapshot_path=snapshot.path,
        patch=patch,
        command=f"""
            pip install mutmut
            mutmut run \
                --paths-to-mutate={','.join(modified_files)} \
                --tests-dir=tests/ \
                --runner='pytest {feature_tests} -x -q' \
                --no-progress
            mutmut results
        """,
        timeout=300,  # mutation testing is slow, 5min limit
    )

    stats = parse_mutmut_results(result.stdout)

    return MutationResult(
        passed=stats.kill_rate >= 0.70,
        kill_rate=stats.kill_rate,
        killed=stats.killed,
        survived=stats.survived,
        timeout=stats.timeout,
        total=stats.total,
        surviving_mutants=stats.surviving_mutant_details,
    )
```

---

## 12. Multi-Agent LLM Orchestration

### Agent Architecture

Each pipeline stage uses a specialized Claude agent with a focused system prompt, specific tools, and structured output:

```python
class AgentConfig:
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 8192
    temperature: float = 0.3            # low for consistency
    tools: list[dict] = []              # stage-specific tools
    system_prompt: str = ""             # stage-specific personality
    output_schema: type[BaseModel]      # Pydantic model for structured output

AGENTS = {
    "cartographer": AgentConfig(
        system_prompt=CARTOGRAPHER_PROMPT,
        tools=[file_reader, ast_analyzer, graph_builder],
        output_schema=CodebaseMap,
        max_tokens=16384,               # needs room for large repos
    ),
    "architect": AgentConfig(
        system_prompt=ARCHITECT_PROMPT,
        tools=[extension_scorer, diversity_ranker],
        output_schema=TaskCandidateList,
    ),
    "specifier": AgentConfig(
        system_prompt=SPECIFIER_PROMPT,
        tools=[requirement_scorer, ambiguity_checker],
        output_schema=TaskRequirements,
    ),
    "implementer": AgentConfig(
        system_prompt=IMPLEMENTER_PROMPT,
        tools=[file_reader, convention_checker, lint_runner],
        output_schema=ReferenceImplementation,
        max_tokens=16384,
        temperature=0.2,                # very low for code gen
    ),
    "tester": AgentConfig(
        system_prompt=TESTER_PROMPT,
        tools=[file_reader, coverage_analyzer],
        output_schema=TestSuite,
    ),
    "validator": AgentConfig(
        system_prompt=VALIDATOR_PROMPT,
        tools=[sandbox_executor, mutation_runner, result_parser],
        output_schema=ValidationReport,
    ),
}
```

### Prompt Caching Strategy

```
Repository files are large — sending them with every agent call is expensive.
Claude's prompt caching makes the FIRST call expensive and subsequent calls ~90% cheaper.

Strategy:
1. Cache the repo context as a system-level cache block
2. All 6 agents share the same cached repo context
3. Only the stage-specific instructions change per call

Cost model (per task, ~100K token repo):
  Without caching: 6 calls × 100K = 600K input tokens
  With caching:    1 × 100K + 5 × 100K × 0.1 = 150K effective tokens
  Savings: 75%
```

```python
async def run_agent(
    agent_name: str,
    repo_context: str,
    stage_input: dict,
) -> BaseModel:
    config = AGENTS[agent_name]

    response = await anthropic.messages.create(
        model=config.model,
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        system=[
            {
                "type": "text",
                "text": repo_context,
                "cache_control": {"type": "ephemeral"},  # prompt caching
            },
            {
                "type": "text",
                "text": config.system_prompt,
            },
        ],
        messages=[
            {"role": "user", "content": json.dumps(stage_input)},
        ],
        tools=config.tools,
    )

    return config.output_schema.model_validate_json(
        extract_structured_output(response)
    )
```

### Self-Healing Pipeline

When a stage fails, the pipeline doesn't just retry — it feeds the error back to the agent:

```python
async def run_with_refinement(
    agent_name: str,
    repo_context: str,
    stage_input: dict,
    validator_fn: Callable,
    max_rounds: int = 3,
) -> BaseModel:
    """Run an agent with iterative refinement on validation failure."""

    for round_num in range(max_rounds):
        result = await run_agent(agent_name, repo_context, stage_input)
        validation = await validator_fn(result)

        if validation.passed:
            return result

        # Feed specific failure back
        stage_input = {
            **stage_input,
            "previous_attempt": result.model_dump(),
            "validation_errors": validation.errors,
            "refinement_round": round_num + 1,
            "specific_feedback": validation.feedback,
        }

        await emit_event(f"Refinement round {round_num + 1}: {validation.summary}")

    raise PipelineError(f"{agent_name} failed after {max_rounds} refinement rounds")
```

---

## 13. Project Structure

```
escapevelocity/
├── backend/
│   ├── pyproject.toml                    # Poetry/PDM config
│   ├── Dockerfile
│   ├── alembic/                          # DB migrations
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                       # FastAPI app factory
│   │   ├── config.py                     # Settings (pydantic-settings)
│   │   ├── dependencies.py               # Dependency injection
│   │   │
│   │   ├── api/                          # HTTP layer
│   │   │   ├── __init__.py
│   │   │   ├── repositories.py
│   │   │   ├── pipelines.py
│   │   │   ├── tasks.py
│   │   │   ├── analyses.py
│   │   │   └── events.py                 # SSE endpoints
│   │   │
│   │   ├── models/                       # SQLAlchemy models
│   │   │   ├── __init__.py
│   │   │   ├── repository.py
│   │   │   ├── snapshot.py
│   │   │   ├── analysis.py
│   │   │   ├── task_package.py
│   │   │   ├── implementation.py
│   │   │   ├── test_suite.py
│   │   │   ├── validation.py
│   │   │   └── pipeline.py
│   │   │
│   │   ├── schemas/                      # Pydantic request/response schemas
│   │   │   ├── __init__.py
│   │   │   ├── repository.py
│   │   │   ├── pipeline.py
│   │   │   ├── task.py
│   │   │   └── validation.py
│   │   │
│   │   ├── pipeline/                     # Core engine
│   │   │   ├── __init__.py
│   │   │   ├── orchestrator.py           # Pipeline state machine
│   │   │   ├── cartographer.py           # Stage 1: Code analysis
│   │   │   ├── architect.py              # Stage 2: Task selection
│   │   │   ├── specifier.py              # Stage 3: Requirement generation
│   │   │   ├── implementer.py            # Stage 4: Code generation
│   │   │   ├── tester.py                 # Stage 5: Test generation
│   │   │   └── validator.py              # Stage 6: Validation
│   │   │
│   │   ├── analysis/                     # Code analysis engine
│   │   │   ├── __init__.py
│   │   │   ├── ast_parser.py             # tree-sitter multi-language parsing
│   │   │   ├── graph_builder.py          # dependency + call graph (NetworkX)
│   │   │   ├── extension_detector.py     # extension point scoring
│   │   │   ├── convention_extractor.py   # coding style fingerprint
│   │   │   ├── complexity.py             # cyclomatic + cognitive complexity
│   │   │   └── test_infra_detector.py    # test framework detection
│   │   │
│   │   ├── agents/                       # LLM orchestration
│   │   │   ├── __init__.py
│   │   │   ├── base.py                   # Base agent class
│   │   │   ├── prompts/                  # System prompts per agent
│   │   │   │   ├── cartographer.md
│   │   │   │   ├── architect.md
│   │   │   │   ├── specifier.md
│   │   │   │   ├── implementer.md
│   │   │   │   ├── tester.md
│   │   │   │   └── validator.md
│   │   │   ├── client.py                 # Claude API client with caching
│   │   │   └── refinement.py             # Self-healing retry logic
│   │   │
│   │   ├── sandbox/                      # Isolated execution
│   │   │   ├── __init__.py
│   │   │   ├── manager.py                # Container lifecycle
│   │   │   ├── image_builder.py          # Per-repo image builder
│   │   │   ├── executor.py               # Command execution
│   │   │   └── security.py               # Security config
│   │   │
│   │   ├── diversity/                    # Task diversity engine
│   │   │   ├── __init__.py
│   │   │   ├── embeddings.py             # Text embedding for similarity
│   │   │   ├── mmr.py                    # Maximal Marginal Relevance
│   │   │   └── difficulty.py             # Difficulty calibration
│   │   │
│   │   └── workers/                      # ARQ background workers
│   │       ├── __init__.py
│   │       ├── analysis_worker.py
│   │       ├── pipeline_worker.py
│   │       └── sandbox_worker.py
│   │
│   └── tests/
│       ├── conftest.py
│       ├── test_api/
│       ├── test_pipeline/
│       ├── test_analysis/
│       ├── test_sandbox/
│       └── test_diversity/
│
├── frontend/
│   ├── package.json
│   ├── next.config.ts
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   ├── app/                              # Next.js App Router (see §8)
│   ├── components/
│   │   ├── ui/                           # shadcn/ui components
│   │   ├── pipeline/
│   │   │   ├── PipelineLiveView.tsx      # Real-time pipeline tracker
│   │   │   ├── StageCard.tsx             # Individual stage display
│   │   │   └── StageTimeline.tsx         # Animated timeline
│   │   ├── task/
│   │   │   ├── TaskCard.tsx              # Task package summary card
│   │   │   ├── RequirementsView.tsx      # Requirements display
│   │   │   ├── ImplementationDiff.tsx    # Monaco diff viewer
│   │   │   └── ValidationBadges.tsx      # 5-gate status badges
│   │   ├── analysis/
│   │   │   ├── DependencyGraph.tsx       # ReactFlow graph
│   │   │   └── ComplexityHeatmap.tsx     # File complexity visualization
│   │   └── common/
│   │       ├── CodeBlock.tsx             # Shiki syntax highlighting
│   │       ├── SSEProvider.tsx           # EventSource wrapper
│   │       └── StatsCard.tsx             # Dashboard stat tiles
│   ├── lib/
│   │   ├── api.ts                        # TanStack Query + API client
│   │   ├── sse.ts                        # SSE connection manager
│   │   └── types.ts                      # Shared TypeScript types
│   └── hooks/
│       ├── usePipelineEvents.ts
│       ├── useTaskPackage.ts
│       └── useCodeAnalysis.ts
│
├── docker-compose.yml                    # Full stack: API, DB, Redis, MinIO
├── docker-compose.dev.yml                # Dev overrides (hot reload, debug)
├── Makefile                              # Common commands
└── README.md
```

---

## 14. Implementation Roadmap

### Phase 1: Foundation (Day 1 Morning — 4 hours)

```
Priority: Get data flowing end-to-end

□ Project scaffolding (FastAPI + Next.js + Docker Compose)
□ PostgreSQL schema + Alembic migrations
□ Repository ingestion: clone, snapshot, store metadata
□ Basic API: POST /repositories, POST /snapshots
□ Frontend: Dashboard shell + repository form
```

### Phase 2: Code Analysis Engine (Day 1 Afternoon — 4 hours)

```
Priority: The Cartographer must work

□ tree-sitter integration (Python + JavaScript/TypeScript grammars)
□ AST parsing → module extraction
□ Dependency graph construction (NetworkX)
□ Extension point detection algorithm
□ Convention fingerprinting
□ API: GET /analyses/{id}
□ Frontend: Analysis visualization (dependency graph)
```

### Phase 3: LLM Pipeline Core (Day 1 Evening — 4 hours)

```
Priority: Tasks must generate

□ Claude API client with prompt caching
□ Architect agent: extension points → task candidates
□ Specifier agent: candidates → requirements
□ MMR diversity selection
□ Requirement quality scoring
□ API: POST /pipelines + SSE events
□ Frontend: Pipeline live view (SSE)
```

### Phase 4: Implementation & Test Generation (Day 2 Morning — 4 hours)

```
Priority: Complete artifacts

□ Implementer agent: requirements → patches
□ Convention-aware code generation
□ Tester agent: feature tests + regression tests
□ Test sufficiency scoring
□ Iterative refinement loop (3 rounds max)
```

### Phase 5: Sandbox & Validation (Day 2 Afternoon — 4 hours)

```
Priority: Prove everything works

□ Docker sandbox manager
□ Build check (Gate 1)
□ Feature test execution (Gate 2)
□ Regression test execution (Gate 3)
□ Differential testing — tests fail without impl (Gate 4)
□ Mutation testing via mutmut (Gate 5)
□ Certification pipeline
□ Frontend: Validation report view
```

### Phase 6: Polish & Demo (Day 2 Evening — 4 hours)

```
Priority: Win the demo

□ Task package export (JSON schema)
□ Batch generation + statistics
□ Frontend animations (Framer Motion)
□ Error handling + edge cases
□ Demo script with live generation
□ Prepare sample task packages as evidence
□ Slide deck for presentation
```

---

## 15. Demo Strategy

### The 5-Minute Demo Script

**Minute 0-1: The Problem**
> "SWE-bench changed how we evaluate AI coding systems — but it was hand-curated from GitHub issues.
> What if we could generate benchmarks automatically, from any repo, on demand?"

**Minute 1-2: Live Generation**
- Paste a GitHub URL (e.g., a Flask shopping cart app)
- Click "Generate Tasks"
- Show the pipeline live view — stages lighting up in real-time
- Narrate: "Cartographer is mapping the codebase... found 23 extension points across 47 files..."

**Minute 2-3: The Output**
- Show a certified task package
- Walk through: requirements → implementation diff (Monaco editor) → test suite
- Highlight: "These acceptance criteria are testable. Each one maps to a specific test."

**Minute 3-4: The Proof**
- Show the validation report: all five gates green
- Zoom in on differential testing: "11 of 12 feature tests fail when we remove the implementation. This proves the tests actually test the feature."
- Show mutation kill rate: "82% — the tests catch real bugs, not just happy paths."

**Minute 4-5: Variation & Scale**
- Show 3-5 generated tasks side by side
- Point out they vary by type (API endpoint, business rule, data model)
- Show the diversity visualization
- Close: "Every task is grounded in real code analysis, validated end-to-end, and packaged in a standard interface. This is benchmark generation at scale."

### Killer Differentiators to Emphasize

1. **Five-gate validation** — nobody else proves tests catch bugs via mutation testing
2. **Differential testing** — the SWE-bench principle, automated
3. **Convention fingerprinting** — generated code matches the repo's style
4. **MMR diversity** — tasks vary in behavior, not just names
5. **Self-healing pipeline** — agents iterate on their own failures

---

## Appendix A: Environment Variables

```env
# Database
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/escapevelocity
REDIS_URL=redis://localhost:6379/0

# Object Storage
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=escapevelocity

# LLM
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODEL=claude-sonnet-4-20250514
LLM_MAX_RETRIES=3
LLM_CACHE_ENABLED=true

# Sandbox
DOCKER_HOST=unix:///var/run/docker.sock
SANDBOX_RUNTIME=runsc
SANDBOX_TIMEOUT=120
SANDBOX_MEMORY_LIMIT=512m
SANDBOX_CPU_LIMIT=1.0

# App
APP_ENV=development
APP_PORT=8000
FRONTEND_URL=http://localhost:3000
CORS_ORIGINS=["http://localhost:3000"]
```

## Appendix B: Docker Compose

```yaml
version: "3.9"

services:
  api:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/escapevelocity
      - REDIS_URL=redis://redis:6379/0
      - MINIO_ENDPOINT=minio:9000
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_started
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock  # Docker-in-Docker for sandbox

  worker:
    build: ./backend
    command: arq app.workers.WorkerSettings
    environment:
      - DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/escapevelocity
      - REDIS_URL=redis://redis:6379/0
    depends_on:
      - db
      - redis
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    environment:
      - NEXT_PUBLIC_API_URL=http://localhost:8000

  db:
    image: postgres:16-alpine
    environment:
      - POSTGRES_DB=escapevelocity
      - POSTGRES_USER=postgres
      - POSTGRES_PASSWORD=postgres
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  minio:
    image: minio/minio
    command: server /data --console-address ":9001"
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      - MINIO_ROOT_USER=minioadmin
      - MINIO_ROOT_PASSWORD=minioadmin
    volumes:
      - miniodata:/data

volumes:
  pgdata:
  miniodata:
```

## Appendix C: Key Metrics to Track

| Metric | Target | Why |
|--------|--------|-----|
| Task certification rate | ≥ 70% | Most generated tasks should pass all 5 gates |
| Avg pipeline duration | < 10 min | Demo-friendly speed |
| Mutation kill rate | ≥ 70% | Tests must be meaningful |
| Differential pass rate | ≥ 90% | Tests must detect missing implementation |
| Requirement clarity score | ≥ 4.0/5.0 | Tasks must be unambiguous |
| Task diversity (avg pairwise distance) | ≥ 0.4 | Tasks must vary meaningfully |
| Refinement rounds needed | ≤ 2 avg | Pipeline should converge fast |
