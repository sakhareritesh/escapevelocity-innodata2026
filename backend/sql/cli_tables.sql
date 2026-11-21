-- CLI Projects and Analyses tables for EscapeVelocity CLI push feature
-- Run this in the Supabase SQL Editor

CREATE TABLE IF NOT EXISTS cli_projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    project_path TEXT,
    last_analysis JSONB,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS cli_analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES cli_projects(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'completed',
    result JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_cli_analyses_project_id ON cli_analyses(project_id);
CREATE INDEX IF NOT EXISTS idx_cli_projects_name ON cli_projects(name);

-- Auto-update updated_at on cli_projects
CREATE OR REPLACE FUNCTION update_cli_projects_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS trigger_cli_projects_updated_at ON cli_projects;
CREATE TRIGGER trigger_cli_projects_updated_at
    BEFORE UPDATE ON cli_projects
    FOR EACH ROW
    EXECUTE FUNCTION update_cli_projects_updated_at();
