"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Camera,
  Loader2,
  GitCommit,
  HardDrive,
  FileCode,
  AlertCircle,
  AlertTriangle,
  Clock,
  Microscope,
  Network,
  Code2,
  TestTube2,
  Zap,
  Trash2,
  X,
  CheckCircle2,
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
  deleteRepository,
  runAnalysis,
  type RepositoryDetail,
  type Snapshot,
  type Analysis,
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
  const router = useRouter();
  const repoId = params.id as string;

  const [repo, setRepo] = useState<RepositoryDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [snapshotLoading, setSnapshotLoading] = useState(false);
  const [deleteConfirm, setDeleteConfirm] = useState(false);
  const [deleteLoading, setDeleteLoading] = useState(false);

  const [toast, setToast] = useState<{
    message: string;
    type: "error" | "warning" | "success";
  } | null>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  function showToast(message: string, type: "error" | "warning" | "success" = "error") {
    if (toastTimer.current) clearTimeout(toastTimer.current);
    setToast({ message, type });
    const duration = type === "error" ? 8000 : 4000;
    toastTimer.current = setTimeout(() => setToast(null), duration);
  }

  function classifyError(message: string): "error" | "warning" {
    const warningPatterns = ["already exists", "already registered", "duplicate"];
    return warningPatterns.some((p) => message.toLowerCase().includes(p))
      ? "warning"
      : "error";
  }

  const loadRepo = useCallback(async () => {
    try {
      setLoading(true);
      const data = await getRepository(repoId);
      setRepo(data);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to load repository");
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
      showToast("Snapshot created successfully", "success");
      await loadRepo();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to create snapshot";
      showToast(msg, classifyError(msg));
    } finally {
      setSnapshotLoading(false);
    }
  }

  async function handleDelete() {
    setDeleteLoading(true);
    try {
      await deleteRepository(repoId);
      router.push("/repositories");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to delete repository";
      showToast(msg, "error");
      setDeleteLoading(false);
      setDeleteConfirm(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (loadError || !repo) {
    return (
      <div className="py-16 text-center">
        <AlertCircle className="h-12 w-12 text-destructive mx-auto mb-4" />
        <h3 className="text-lg font-medium mb-2">Error</h3>
        <p className="text-muted-foreground mb-4">{loadError}</p>
        <Link href="/repositories">
          <Button variant="outline">Back to Repositories</Button>
        </Link>
      </div>
    );
  }

  return (
    <div>
      {/* Toast Notification */}
      {toast && (
        <div
          className={`mb-6 p-4 rounded-md text-sm flex items-center gap-2 ${
            toast.type === "error"
              ? "bg-destructive/10 text-destructive"
              : toast.type === "warning"
              ? "bg-amber-50 text-amber-700 border border-amber-200"
              : "bg-emerald-50 text-emerald-700 border border-emerald-200"
          }`}
        >
          {toast.type === "error" ? (
            <AlertCircle className="h-4 w-4 flex-shrink-0" />
          ) : toast.type === "warning" ? (
            <AlertTriangle className="h-4 w-4 flex-shrink-0" />
          ) : (
            <CheckCircle2 className="h-4 w-4 flex-shrink-0" />
          )}
          <span className="flex-1">{toast.message}</span>
          <button
            onClick={() => setToast(null)}
            className="ml-2 opacity-60 hover:opacity-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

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

          <div className="flex gap-2">
            <Button onClick={handleSnapshot} disabled={snapshotLoading}>
              {snapshotLoading ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Camera className="mr-2 h-4 w-4" />
              )}
              Create Snapshot
            </Button>
            {deleteConfirm ? (
              <div className="flex gap-1">
                <Button
                  variant="destructive"
                  onClick={handleDelete}
                  disabled={deleteLoading}
                >
                  {deleteLoading && (
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  )}
                  Confirm Delete
                </Button>
                <Button
                  variant="outline"
                  onClick={() => setDeleteConfirm(false)}
                >
                  Cancel
                </Button>
              </div>
            ) : (
              <Button
                variant="outline"
                onClick={() => setDeleteConfirm(true)}
                className="text-destructive hover:text-destructive hover:bg-destructive/10"
              >
                <Trash2 className="mr-2 h-4 w-4" />
                Delete
              </Button>
            )}
          </div>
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
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);

  async function handleAnalyze() {
    setAnalyzing(true);
    setAnalyzeError(null);
    try {
      const result = await runAnalysis(snapshot.id);
      setAnalysis(result);
    } catch (err) {
      setAnalyzeError(
        err instanceof Error ? err.message : "Analysis failed"
      );
    } finally {
      setAnalyzing(false);
    }
  }

  return (
    <div className="rounded-md border">
      <div className="flex items-center justify-between p-4">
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
          {!analysis && (
            <Button
              size="sm"
              variant="outline"
              onClick={handleAnalyze}
              disabled={analyzing}
            >
              {analyzing ? (
                <Loader2 className="mr-2 h-3 w-3 animate-spin" />
              ) : (
                <Microscope className="mr-2 h-3 w-3" />
              )}
              {analyzing ? "Analyzing..." : "Analyze"}
            </Button>
          )}
          {analysis && <Badge variant="success">Analyzed</Badge>}
          <Badge variant="success">Ready</Badge>
        </div>
      </div>

      {analyzeError && (
        <div className="px-4 pb-3">
          <p className="text-sm text-destructive">{analyzeError}</p>
        </div>
      )}

      {analysis && <AnalysisResults analysis={analysis} />}
    </div>
  );
}

function AnalysisResults({ analysis }: { analysis: Analysis }) {
  return (
    <div className="border-t px-4 py-4 bg-muted/30">
      <h4 className="text-sm font-semibold mb-3 flex items-center gap-2">
        <Microscope className="h-4 w-4" />
        Cartographer Analysis
        <span className="text-xs text-muted-foreground font-normal">
          ({analysis.analysis_time_seconds.toFixed(2)}s)
        </span>
      </h4>

      {/* Stats Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <StatCard
          icon={<FileCode className="h-4 w-4" />}
          label="Modules Parsed"
          value={analysis.module_count}
        />
        <StatCard
          icon={<Network className="h-4 w-4" />}
          label="Call Graph Edges"
          value={analysis.call_graph_edges.toLocaleString()}
        />
        <StatCard
          icon={<Zap className="h-4 w-4" />}
          label="Extension Points"
          value={analysis.extension_point_count}
        />
        <StatCard
          icon={<TestTube2 className="h-4 w-4" />}
          label="Tests Found"
          value={analysis.test_infra.test_count}
        />
      </div>

      {/* Conventions */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-4">
        <div className="rounded-md border bg-background p-3">
          <h5 className="text-xs font-semibold text-muted-foreground mb-2">
            Convention Fingerprint
          </h5>
          <div className="grid grid-cols-2 gap-1 text-xs">
            <span className="text-muted-foreground">Naming:</span>
            <span>{analysis.conventions.naming}</span>
            <span className="text-muted-foreground">Imports:</span>
            <span>{analysis.conventions.import_style}</span>
            <span className="text-muted-foreground">Strings:</span>
            <span>{analysis.conventions.string_style}</span>
            <span className="text-muted-foreground">Indent:</span>
            <span>{analysis.conventions.indent}</span>
            <span className="text-muted-foreground">Test Framework:</span>
            <span>{analysis.conventions.test_framework}</span>
            <span className="text-muted-foreground">Type Annotations:</span>
            <span>{analysis.conventions.type_annotations ? "Yes" : "No"}</span>
          </div>
        </div>

        <div className="rounded-md border bg-background p-3">
          <h5 className="text-xs font-semibold text-muted-foreground mb-2">
            Complexity Summary
          </h5>
          <div className="grid grid-cols-2 gap-1 text-xs">
            <span className="text-muted-foreground">Avg Cyclomatic:</span>
            <span>{analysis.complexity_summary.avg_cyclomatic}</span>
            <span className="text-muted-foreground">Max Cyclomatic:</span>
            <span>{analysis.complexity_summary.max_cyclomatic}</span>
            <span className="text-muted-foreground">Files Analyzed:</span>
            <span>{analysis.complexity_summary.files_analyzed}</span>
            <span className="text-muted-foreground">Total LOC:</span>
            <span>{analysis.total_loc.toLocaleString()}</span>
          </div>
        </div>
      </div>

      {/* Top Extension Points */}
      <div className="rounded-md border bg-background p-3">
        <h5 className="text-xs font-semibold text-muted-foreground mb-2">
          Top Extension Points (Task Candidates)
        </h5>
        <div className="space-y-1">
          {analysis.extension_points.slice(0, 10).map((ep, i) => (
            <div
              key={`${ep.file}-${ep.name}-${i}`}
              className="flex items-center gap-2 text-xs py-1"
            >
              <span className="text-muted-foreground w-5 text-right">
                {i + 1}.
              </span>
              <Badge
                variant="outline"
                className="text-[10px] px-1.5 py-0 min-w-[100px] justify-center"
              >
                {ep.type.replace(/_/g, " ")}
              </Badge>
              <code className="font-mono font-medium">{ep.name}</code>
              <span className="text-muted-foreground truncate flex-1">
                {ep.file}
              </span>
              <span className="text-muted-foreground">{ep.loc} LOC</span>
              <Badge
                variant={ep.score > 0.7 ? "success" : "secondary"}
                className="text-[10px] px-1.5 py-0"
              >
                {ep.score.toFixed(3)}
              </Badge>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function StatCard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
}) {
  return (
    <div className="rounded-md border bg-background p-3">
      <div className="flex items-center gap-2 text-muted-foreground mb-1">
        {icon}
        <span className="text-xs">{label}</span>
      </div>
      <span className="text-lg font-bold">{value}</span>
    </div>
  );
}
