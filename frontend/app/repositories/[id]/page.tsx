"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Camera,
  Loader2,
  GitCommit,
  HardDrive,
  FileCode,
  AlertCircle,
  Clock,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  getRepository,
  createSnapshot,
  type RepositoryDetail,
  type Snapshot,
} from "@/lib/api";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function RepositoryDetailPage() {
  const params = useParams();
  const repoId = params.id as string;

  const [repo, setRepo] = useState<RepositoryDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [snapshotLoading, setSnapshotLoading] = useState(false);

  const loadRepo = useCallback(async () => {
    try {
      setLoading(true);
      const data = await getRepository(repoId);
      setRepo(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repository");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  useEffect(() => {
    loadRepo();
  }, [loadRepo]);

  async function handleSnapshot() {
    setSnapshotLoading(true);
    try {
      await createSnapshot(repoId);
      await loadRepo();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create snapshot"
      );
    } finally {
      setSnapshotLoading(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (error || !repo) {
    return (
      <div className="py-16 text-center">
        <AlertCircle className="h-12 w-12 text-destructive mx-auto mb-4" />
        <h3 className="text-lg font-medium mb-2">Error</h3>
        <p className="text-muted-foreground mb-4">{error}</p>
        <Link href="/repositories">
          <Button variant="outline">Back to Repositories</Button>
        </Link>
      </div>
    );
  }

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <Link
          href="/repositories"
          className="text-sm text-muted-foreground hover:text-foreground inline-flex items-center gap-1 mb-4"
        >
          <ArrowLeft className="h-3 w-3" />
          Back to Repositories
        </Link>

        <div className="flex items-start justify-between">
          <div>
            <h1 className="text-3xl font-bold tracking-tight">{repo.name}</h1>
            <a
              href={repo.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-muted-foreground hover:text-foreground text-sm"
            >
              {repo.url}
            </a>
            <div className="flex items-center gap-2 mt-2">
              <Badge variant="outline">{repo.default_branch}</Badge>
              {Object.entries(repo.languages)
                .slice(0, 5)
                .map(([lang, pct]) => (
                  <Badge key={lang} variant="secondary">
                    {lang} {Math.round(pct * 100)}%
                  </Badge>
                ))}
            </div>
          </div>

          <Button onClick={handleSnapshot} disabled={snapshotLoading}>
            {snapshotLoading ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Camera className="mr-2 h-4 w-4" />
            )}
            Create Snapshot
          </Button>
        </div>
      </div>

      {/* Snapshots */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Snapshots</CardTitle>
          <CardDescription>
            Each snapshot is an archived copy of the repo at a specific commit,
            ready for analysis and task generation.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {repo.snapshots.length === 0 ? (
            <div className="text-center py-8">
              <Camera className="h-10 w-10 text-muted-foreground mx-auto mb-3" />
              <p className="text-muted-foreground">
                No snapshots yet. Create one to start generating tasks.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {repo.snapshots.map((snap: Snapshot) => (
                <SnapshotRow key={snap.id} snapshot={snap} />
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function SnapshotRow({ snapshot }: { snapshot: Snapshot }) {
  const meta = snapshot.metadata;

  return (
    <div className="flex items-center justify-between p-4 rounded-md border">
      <div className="flex-1">
        <div className="flex items-center gap-3 mb-1">
          <code className="text-sm font-mono font-medium bg-muted px-2 py-0.5 rounded">
            {snapshot.commit_sha.slice(0, 8)}
          </code>
          {meta.commit_message && (
            <span className="text-sm text-muted-foreground truncate max-w-md">
              {meta.commit_message}
            </span>
          )}
        </div>
        <div className="flex items-center gap-4 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <Clock className="h-3 w-3" />
            {formatDate(snapshot.created_at)}
          </span>
          {meta.file_count != null && (
            <span className="flex items-center gap-1">
              <FileCode className="h-3 w-3" />
              {meta.file_count} files
            </span>
          )}
          {meta.archive_size_bytes != null && (
            <span className="flex items-center gap-1">
              <HardDrive className="h-3 w-3" />
              {formatBytes(meta.archive_size_bytes)}
            </span>
          )}
          <span className="flex items-center gap-1">
            <GitCommit className="h-3 w-3" />
            {snapshot.branch}
          </span>
        </div>
      </div>

      <div className="flex gap-2 ml-4">
        <Badge variant="success">Ready</Badge>
      </div>
    </div>
  );
}
