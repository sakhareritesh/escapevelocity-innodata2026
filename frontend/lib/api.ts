const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001";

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

// ── Health ────────────────────────────────────────────────────

export async function healthCheck(): Promise<{
  status: string;
  service: string;
  version: string;
}> {
  return request("/health");
}
