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

// ── Health ────────────────────────────────────────────────────

export async function healthCheck(): Promise<{
  status: string;
  service: string;
  version: string;
}> {
  return request("/health");
}
