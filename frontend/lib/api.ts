const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8002";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...options?.headers },
    ...options,
  });

  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

// ── Types ─────────────────────────────────────────────────────

export interface Repository {
  id: string;
  url: string;
  name: string;
  default_branch: string;
  languages: Record<string, number>;
  created_at: string;
  snapshot_count: number;
}

export interface Snapshot {
  id: string;
  repository_id: string;
  commit_sha: string;
  branch: string | null;
  snapshot_path: string;
  metadata: {
    archive_size_bytes?: number;
    file_count?: number;
    languages?: Record<string, number>;
    commit_message?: string;
  };
  created_at: string;
}

export interface RepositoryDetail extends Repository {
  snapshots: Snapshot[];
}

// ── Repository API ────────────────────────────────────────────

export async function createRepository(data: {
  url: string;
  name?: string;
  branch?: string;
}): Promise<Repository> {
  return request<Repository>("/api/v1/repositories", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function listRepositories(): Promise<Repository[]> {
  return request<Repository[]>("/api/v1/repositories");
}

export async function getRepository(id: string): Promise<RepositoryDetail> {
  return request<RepositoryDetail>(`/api/v1/repositories/${id}`);
}

export async function deleteRepository(id: string): Promise<void> {
  return request<void>(`/api/v1/repositories/${id}`, {
    method: "DELETE",
  });
}

// ── Commits API ──────────────────────────────────────────────

export interface Commit {
  sha: string;
  sha_short: string;
  message: string;
  author: string;
  date: string;
  has_snapshot: boolean;
}

export async function listCommits(
  repoId: string,
  limit: number = 20
): Promise<Commit[]> {
  return request<Commit[]>(
    `/api/v1/repositories/${repoId}/commits?limit=${limit}`
  );
}

// ── Snapshot API ──────────────────────────────────────────────

export async function createSnapshot(
  repoId: string,
  commitSha?: string
): Promise<Snapshot> {
  return request<Snapshot>(`/api/v1/repositories/${repoId}/snapshots`, {
    method: "POST",
    body: JSON.stringify({ commit_sha: commitSha || null }),
  });
}

// ── Analysis API ─────────────────────────────────────────────

export interface ExtensionPoint {
  file: string;
  name: string;
  kind: string;
  type: string;
  score: number;
  cyclomatic_complexity: number;
  has_tests: boolean;
  loc: number;
}

export interface Analysis {
  id: string;
  snapshot_id: string;
  status: string;
  language_breakdown: Record<string, number>;
  total_files: number;
  total_loc: number;
  module_count: number;
  dependency_edges: number;
  call_graph_edges: number;
  extension_point_count: number;
  extension_points: ExtensionPoint[];
  conventions: {
    naming: string;
    import_style: string;
    string_style: string;
    docstring_style: string;
    test_framework: string;
    indent: string;
    type_annotations: boolean;
  };
  test_infra: {
    framework: string;
    test_dir: string | null;
    test_file_count: number;
    test_count: number;
  };
  complexity_summary: {
    avg_cyclomatic: number;
    max_cyclomatic: number;
    files_analyzed: number;
  };
  analysis_time_seconds: number;
}

export async function runAnalysis(
  snapshotId: string,
  force: boolean = false
): Promise<Analysis> {
  return request<Analysis>("/api/v1/analyses", {
    method: "POST",
    body: JSON.stringify({ snapshot_id: snapshotId, force }),
  });
}

export async function getAnalysis(analysisId: string): Promise<Analysis> {
  return request<Analysis>(`/api/v1/analyses/${analysisId}`);
}

// ── Pipeline API ─────────────────────────────────────────────

export interface PipelineEvent {
  stage: string;
  status: string;
  message: string;
  progress: number;
  result?: PipelineResult;
}

export interface GateInfo {
  gate: string;
  gate_number: number;
  passed: boolean;
  duration_ms: number;
  output: string;
  details: Record<string, unknown>;
}

export interface ValidationInfo {
  certified: boolean;
  skipped: boolean;
  skip_reason: string;
  total_duration_ms: number;
  gates: GateInfo[];
}

export interface TaskPackage {
  title: string;
  summary: string;
  difficulty: string;
  target_file: string;
  target_name: string;
  extension_type: string;
  estimated_loc: number;
  skills_tested: string[];
  requirements: { id: string; description: string; priority: string }[];
  acceptance_criteria: string[];
  quality_score: {
    overall_score: number;
    passed: boolean;
    feedback?: string;
  };
  implementation: {
    files: { path: string; content: string; action: string; description?: string }[];
    implementation_notes?: string;
  };
  tests: {
    feature_tests: { path: string; content: string; description?: string }[];
    regression_tests: { path: string; content: string; description?: string }[];
    test_quality_score?: { overall_score: number; passed: boolean };
    coverage_summary?: Record<string, number>;
  };
  validation?: ValidationInfo;
}

export interface PipelineResult {
  tasks: TaskPackage[];
  token_usage: {
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: number;
  };
  total_time: number;
  stages: Record<string, Record<string, unknown>>;
}

export interface ProviderInfo {
  id: string;
  name: string;
  configured: boolean;
  default_model: string;
}

export async function listProviders(): Promise<{
  providers: ProviderInfo[];
  active_provider: string;
}> {
  return request("/api/v1/pipelines/providers");
}

export function generateTasksSSE(
  analysis: Analysis,
  snapshotId: string,
  numTasks: number = 5,
  onEvent: (event: PipelineEvent) => void,
  onComplete: (result: PipelineResult) => void,
  onError: (error: string) => void,
  provider?: string,
): AbortController {
  const controller = new AbortController();

  fetch(`${API_BASE}/api/v1/pipelines/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      analysis: {
        language_breakdown: analysis.language_breakdown,
        total_files: analysis.total_files,
        total_loc: analysis.total_loc,
        module_count: analysis.module_count,
        dependency_edges: analysis.dependency_edges,
        call_graph_edges: analysis.call_graph_edges,
        extension_point_count: analysis.extension_point_count,
        extension_points: analysis.extension_points,
        conventions: analysis.conventions,
        test_infra: analysis.test_infra,
        complexity_summary: analysis.complexity_summary,
      },
      num_tasks: numTasks,
      snapshot_id: snapshotId,
      run_validation: true,
      ...(provider ? { provider } : {}),
    }),
    signal: controller.signal,
  })
    .then(async (res) => {
      if (!res.ok) {
        const body = await res.json().catch(() => ({ detail: res.statusText }));
        onError(body.detail || `Request failed: ${res.status}`);
        return;
      }

      const reader = res.body?.getReader();
      if (!reader) {
        onError("No response stream");
        return;
      }

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const data = JSON.parse(line.slice(6));
            if (data.stage === "complete" && data.result) {
              onComplete(data.result);
            } else if (data.stage === "error") {
              onError(data.message || "Pipeline failed");
            } else {
              onEvent(data);
            }
          } catch {
            // skip malformed JSON
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== "AbortError") {
        onError(err.message || "Connection failed");
      }
    });

  return controller;
}

// ── Health ────────────────────────────────────────────────────

export async function healthCheck(): Promise<{
  status: string;
  service: string;
  version: string;
}> {
  return request("/health");
}
