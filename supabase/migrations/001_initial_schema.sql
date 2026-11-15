-- ============================================================
-- EscapeVelocity — Initial Schema
-- Run this in the Supabase SQL Editor (Dashboard → SQL Editor)
-- ============================================================

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── 1. Repositories ──────────────────────────────────────────

CREATE TABLE IF NOT EXISTS repositories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url TEXT NOT NULL,
    name TEXT NOT NULL,
    default_branch TEXT NOT NULL DEFAULT 'main',
    languages JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── 2. Repo Snapshots ────────────────────────────────────────

CREATE TABLE IF NOT EXISTS repo_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    repository_id UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    commit_sha VARCHAR(40) NOT NULL,
    branch TEXT,
    snapshot_path TEXT,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    UNIQUE(repository_id, commit_sha)
);

-- ── 3. Code Analyses ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS code_analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id UUID NOT NULL REFERENCES repo_snapshots(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    language_breakdown JSONB,
    dependency_graph JSONB,
    call_graph JSONB,
    extension_points JSONB,
    conventions JSONB,
    complexity_map JSONB,
    test_infrastructure JSONB,
    duration_ms INTEGER,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);

-- ── 4. Pipeline Runs ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id UUID NOT NULL REFERENCES repo_snapshots(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'queued',
    current_stage VARCHAR(30),
    config JSONB NOT NULL DEFAULT '{}',
    progress JSONB NOT NULL DEFAULT '{}',
    error TEXT,
    tasks_generated INTEGER DEFAULT 0,
    tasks_certified INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);

-- ── 5. Task Packages ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS task_packages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pipeline_run_id UUID REFERENCES pipeline_runs(id) ON DELETE CASCADE,
    analysis_id UUID REFERENCES code_analyses(id) ON DELETE SET NULL,
    snapshot_id UUID NOT NULL REFERENCES repo_snapshots(id),
    status VARCHAR(20) NOT NULL DEFAULT 'generating',
    task_type VARCHAR(50) NOT NULL,
    difficulty VARCHAR(10),
    difficulty_raw FLOAT,

    -- Requirements
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    acceptance_criteria JSONB NOT NULL DEFAULT '[]',
    input_output_examples JSONB,
    constraints JSONB,
    affected_files JSONB,
    estimated_loc INTEGER,
    tags JSONB NOT NULL DEFAULT '[]',

    -- Quality scores
    requirement_quality_score FLOAT,
    clarity_score FLOAT,
    testability_score FLOAT,
    completeness_score FLOAT,

    -- Metadata
    generation_config JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    certified_at TIMESTAMPTZ
);

-- ── 6. Reference Implementations ─────────────────────────────

CREATE TABLE IF NOT EXISTS reference_implementations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES task_packages(id) ON DELETE CASCADE,
    patch_content TEXT NOT NULL,
    modified_files JSONB NOT NULL DEFAULT '[]',
    created_files JSONB NOT NULL DEFAULT '[]',
    implementation_notes TEXT,
    refinement_rounds INTEGER NOT NULL DEFAULT 0,
    lint_pass BOOLEAN,
    typecheck_pass BOOLEAN,
    build_pass BOOLEAN,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── 7. Test Suites ───────────────────────────────────────────

CREATE TABLE IF NOT EXISTS test_suites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES task_packages(id) ON DELETE CASCADE,
    feature_tests TEXT NOT NULL,
    regression_tests TEXT,
    feature_test_count INTEGER NOT NULL DEFAULT 0,
    regression_test_count INTEGER NOT NULL DEFAULT 0,
    sufficiency_score FLOAT,
    criterion_coverage FLOAT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── 8. Validation Runs ───────────────────────────────────────

CREATE TABLE IF NOT EXISTS validation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES task_packages(id) ON DELETE CASCADE,
    implementation_id UUID REFERENCES reference_implementations(id),
    test_suite_id UUID REFERENCES test_suites(id),

    -- Five validation gates
    build_pass BOOLEAN,
    build_output TEXT,
    feature_tests_pass BOOLEAN,
    feature_tests_output TEXT,
    regression_tests_pass BOOLEAN,
    regression_tests_output TEXT,
    differential_pass BOOLEAN,
    differential_output TEXT,
    mutation_kill_rate FLOAT,
    mutation_details JSONB,
    mutation_pass BOOLEAN,

    -- Computed aggregate
    all_checks_pass BOOLEAN GENERATED ALWAYS AS (
        COALESCE(build_pass, FALSE)
        AND COALESCE(feature_tests_pass, FALSE)
        AND COALESCE(regression_tests_pass, FALSE)
        AND COALESCE(differential_pass, FALSE)
        AND COALESCE(mutation_pass, FALSE)
    ) STORED,

    duration_ms INTEGER,
    sandbox_image TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── Indexes ──────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_repo_snapshots_repo
    ON repo_snapshots(repository_id);

CREATE INDEX IF NOT EXISTS idx_code_analyses_snapshot
    ON code_analyses(snapshot_id);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_snapshot
    ON pipeline_runs(snapshot_id);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_status
    ON pipeline_runs(status);

CREATE INDEX IF NOT EXISTS idx_task_packages_pipeline
    ON task_packages(pipeline_run_id);

CREATE INDEX IF NOT EXISTS idx_task_packages_snapshot
    ON task_packages(snapshot_id);

CREATE INDEX IF NOT EXISTS idx_task_packages_status
    ON task_packages(status);

CREATE INDEX IF NOT EXISTS idx_ref_impl_task
    ON reference_implementations(task_id);

CREATE INDEX IF NOT EXISTS idx_test_suites_task
    ON test_suites(task_id);

CREATE INDEX IF NOT EXISTS idx_validation_runs_task
    ON validation_runs(task_id);

-- ── Realtime ─────────────────────────────────────────────────
-- Enable Supabase Realtime for tables the frontend subscribes to.
-- Run these AFTER creating the tables.

ALTER PUBLICATION supabase_realtime ADD TABLE pipeline_runs;
ALTER PUBLICATION supabase_realtime ADD TABLE task_packages;

-- ── Updated-at trigger ───────────────────────────────────────

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER set_repositories_updated_at
    BEFORE UPDATE ON repositories
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();
