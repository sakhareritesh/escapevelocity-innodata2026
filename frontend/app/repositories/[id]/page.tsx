"use client";

import { useEffect, useState, useCallback, useRef, useMemo } from "react";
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
  TestTube2,
  Zap,
  Trash2,
  X,
  CheckCircle2,
  GitBranch,
  History,
  ChevronDown,
  ChevronUp,
  User,
  FolderArchive,
  Play,
  Square,
  Shield,
  ShieldCheck,
  ShieldX,
  Download,
  Minus,
  FlaskConical,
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
import { Input } from "@/components/ui/input";
import {
  getRepository,
  createSnapshot,
  deleteRepository,
  runAnalysis,
  listCommits,
  generateTasksSSE,
  listProviders,
  type RepositoryDetail,
  type Snapshot,
  type Analysis,
  type Commit,
  type PipelineEvent,
  type PipelineResult,
  type TaskPackage,
  type ProviderInfo,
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

function formatCommitDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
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

  const [commits, setCommits] = useState<Commit[]>([]);
  const [commitsLoading, setCommitsLoading] = useState(false);
  const [showCommits, setShowCommits] = useState(false);
  const [selectedCommit, setSelectedCommit] = useState<string | null>(null);
  const [manualSha, setManualSha] = useState("");

  const [toast, setToast] = useState<{
    message: string;
    type: "error" | "warning" | "success";
  } | null>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  function showToast(
    message: string,
    type: "error" | "warning" | "success" = "error"
  ) {
    if (toastTimer.current) clearTimeout(toastTimer.current);
    setToast({ message, type });
    const duration = type === "error" ? 8000 : 4000;
    toastTimer.current = setTimeout(() => setToast(null), duration);
  }

  function classifyError(message: string): "error" | "warning" {
    const warningPatterns = [
      "already exists",
      "already registered",
      "duplicate",
    ];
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
      setLoadError(
        err instanceof Error ? err.message : "Failed to load repository"
      );
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  useEffect(() => {
    loadRepo();
  }, [loadRepo]);

  async function handleLoadCommits() {
    if (commits.length > 0) {
      setShowCommits(!showCommits);
      return;
    }
    setCommitsLoading(true);
    setShowCommits(true);
    try {
      const data = await listCommits(repoId);
      setCommits(data);
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Failed to load commits",
        "error"
      );
    } finally {
      setCommitsLoading(false);
    }
  }

  async function handleSnapshot(commitSha?: string) {
    setSnapshotLoading(true);
    try {
      const sha = commitSha || selectedCommit || manualSha.trim() || undefined;
      await createSnapshot(repoId, sha);
      showToast("Snapshot created successfully", "success");
      setSelectedCommit(null);
      setManualSha("");
      if (commits.length > 0) {
        const refreshed = await listCommits(repoId);
        setCommits(refreshed);
      }
      await loadRepo();
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to create snapshot";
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
      const msg =
        err instanceof Error ? err.message : "Failed to delete repository";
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

      {/* Create Snapshot Section */}
      <Card className="mb-6">
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle className="text-lg flex items-center gap-2">
                <Camera className="h-5 w-5" />
                Create Snapshot
              </CardTitle>
              <CardDescription>
                Snapshot the entire repository at a specific commit. Defaults to
                the latest commit (HEAD) on <code>{repo.default_branch}</code>.
              </CardDescription>
            </div>
            <Button
              onClick={() => handleSnapshot()}
              disabled={snapshotLoading}
            >
              {snapshotLoading ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Camera className="mr-2 h-4 w-4" />
              )}
              {selectedCommit
                ? `Snapshot ${selectedCommit.slice(0, 8)}`
                : "Snapshot HEAD"}
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {/* Manual SHA input */}
            <div className="flex gap-2 items-center">
              <div className="flex-1">
                <Input
                  placeholder="Enter a specific commit SHA (optional)"
                  value={manualSha}
                  onChange={(e) => {
                    setManualSha(e.target.value);
                    setSelectedCommit(null);
                  }}
                  className="font-mono text-sm"
                />
              </div>
              {manualSha.trim() && (
                <Button
                  size="sm"
                  onClick={() => handleSnapshot(manualSha.trim())}
                  disabled={snapshotLoading}
                >
                  {snapshotLoading ? (
                    <Loader2 className="mr-2 h-3 w-3 animate-spin" />
                  ) : (
                    <Camera className="mr-2 h-3 w-3" />
                  )}
                  Snapshot This Commit
                </Button>
              )}
            </div>

            {/* Commit History Toggle */}
            <Button
              variant="outline"
              size="sm"
              onClick={handleLoadCommits}
              className="w-full"
            >
              {commitsLoading ? (
                <Loader2 className="mr-2 h-3 w-3 animate-spin" />
              ) : (
                <History className="mr-2 h-3 w-3" />
              )}
              {showCommits ? "Hide" : "Browse"} Commit History
              {showCommits ? (
                <ChevronUp className="ml-2 h-3 w-3" />
              ) : (
                <ChevronDown className="ml-2 h-3 w-3" />
              )}
            </Button>

            {/* Commit List */}
            {showCommits && (
              <div className="rounded-md border max-h-80 overflow-y-auto">
                {commitsLoading ? (
                  <div className="p-4 text-center">
                    <Loader2 className="h-5 w-5 animate-spin mx-auto text-muted-foreground" />
                    <p className="text-xs text-muted-foreground mt-2">
                      Fetching commits from remote...
                    </p>
                  </div>
                ) : commits.length === 0 ? (
                  <div className="p-4 text-center text-sm text-muted-foreground">
                    No commits found
                  </div>
                ) : (
                  <div className="divide-y">
                    {commits.map((commit, idx) => (
                      <div
                        key={commit.sha}
                        className={`flex items-center gap-3 px-3 py-2 text-sm hover:bg-muted/50 cursor-pointer transition-colors ${
                          selectedCommit === commit.sha
                            ? "bg-primary/5 border-l-2 border-l-primary"
                            : ""
                        }`}
                        onClick={() => {
                          setSelectedCommit(
                            selectedCommit === commit.sha ? null : commit.sha
                          );
                          setManualSha("");
                        }}
                      >
                        <div className="flex items-center gap-1.5 shrink-0">
                          {idx === 0 && (
                            <Badge
                              variant="outline"
                              className="text-[10px] px-1 py-0"
                            >
                              HEAD
                            </Badge>
                          )}
                          <code className="text-xs font-mono bg-muted px-1.5 py-0.5 rounded">
                            {commit.sha_short}
                          </code>
                        </div>
                        <span className="truncate flex-1 text-sm">
                          {commit.message}
                        </span>
                        <span className="text-xs text-muted-foreground flex items-center gap-1 shrink-0">
                          <User className="h-3 w-3" />
                          {commit.author}
                        </span>
                        <span className="text-xs text-muted-foreground shrink-0">
                          {formatCommitDate(commit.date)}
                        </span>
                        {commit.has_snapshot && (
                          <Badge
                            variant="secondary"
                            className="text-[10px] px-1.5 py-0 shrink-0"
                          >
                            snapshotted
                          </Badge>
                        )}
                        {selectedCommit === commit.sha && (
                          <Button
                            size="sm"
                            className="shrink-0 h-6 text-xs"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleSnapshot(commit.sha);
                            }}
                            disabled={
                              snapshotLoading || commit.has_snapshot
                            }
                          >
                            <Camera className="mr-1 h-3 w-3" />
                            Snapshot
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Snapshots */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <FolderArchive className="h-5 w-5" />
            Snapshots
            {repo.snapshots.length > 0 && (
              <Badge variant="secondary" className="ml-1">
                {repo.snapshots.length}
              </Badge>
            )}
          </CardTitle>
          <CardDescription>
            Each snapshot is a full archive of every file in the repository at
            that commit. Click Analyze to run the Cartographer pipeline.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {repo.snapshots.length === 0 ? (
            <div className="text-center py-8">
              <Camera className="h-10 w-10 text-muted-foreground mx-auto mb-3" />
              <p className="text-muted-foreground">
                No snapshots yet. Create one above to start generating tasks.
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
  const [expanded, setExpanded] = useState(false);

  // Pipeline state
  const [generating, setGenerating] = useState(false);
  const [pipelineEvents, setPipelineEvents] = useState<PipelineEvent[]>([]);
  const [pipelineResult, setPipelineResult] = useState<PipelineResult | null>(null);
  const [pipelineError, setPipelineError] = useState<string | null>(null);
  const [showPipeline, setShowPipeline] = useState(false);
  const [numTasks, setNumTasks] = useState(5);
  const abortRef = useRef<AbortController | null>(null);

  // Provider state
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [selectedProvider, setSelectedProvider] = useState<string>("");
  const [providersLoaded, setProvidersLoaded] = useState(false);

  useEffect(() => {
    if (!providersLoaded) {
      listProviders()
        .then((data) => {
          setProviders(data.providers);
          setSelectedProvider(data.active_provider);
          setProvidersLoaded(true);
        })
        .catch(() => setProvidersLoaded(true));
    }
  }, [providersLoaded]);

  async function handleAnalyze(force: boolean = false) {
    setAnalyzing(true);
    setAnalyzeError(null);
    try {
      const result = await runAnalysis(snapshot.id, force);
      setAnalysis(result);
      setExpanded(true);
    } catch (err) {
      setAnalyzeError(
        err instanceof Error ? err.message : "Analysis failed"
      );
    } finally {
      setAnalyzing(false);
    }
  }

  function handleGenerate() {
    if (!analysis) return;
    setGenerating(true);
    setPipelineEvents([]);
    setPipelineResult(null);
    setPipelineError(null);
    setShowPipeline(true);

    const controller = generateTasksSSE(
      analysis,
      snapshot.id,
      numTasks,
      (event) => {
        setPipelineEvents((prev) => [...prev, event]);
      },
      (result) => {
        setPipelineResult(result);
        setGenerating(false);
      },
      (error) => {
        setPipelineError(error);
        setGenerating(false);
      },
      selectedProvider || undefined,
    );
    abortRef.current = controller;
  }

  function handleStopGenerate() {
    abortRef.current?.abort();
    setGenerating(false);
  }

  const languages = meta.languages || {};
  const langEntries = Object.entries(languages).sort((a, b) => b[1] - a[1]);

  return (
    <div className="rounded-md border">
      {/* Snapshot Header */}
      <div className="p-4">
        <div className="flex items-start justify-between">
          <div className="flex-1">
            {/* Commit info line */}
            <div className="flex items-center gap-2 mb-2">
              <GitCommit className="h-4 w-4 text-muted-foreground" />
              <code className="text-sm font-mono font-medium bg-muted px-2 py-0.5 rounded">
                {snapshot.commit_sha.slice(0, 8)}
              </code>
              {meta.commit_message && (
                <span className="text-sm font-medium truncate max-w-md">
                  {meta.commit_message}
                </span>
              )}
              <Badge variant="outline" className="text-[10px] shrink-0">
                commit message
              </Badge>
            </div>

            {/* Metadata row */}
            <div className="flex items-center gap-4 text-xs text-muted-foreground mb-2">
              <span className="flex items-center gap-1">
                <Clock className="h-3 w-3" />
                {formatDate(snapshot.created_at)}
              </span>
              {meta.file_count != null && (
                <span className="flex items-center gap-1">
                  <FileCode className="h-3 w-3" />
                  {meta.file_count} files (all files in repo at this commit)
                </span>
              )}
              {meta.archive_size_bytes != null && (
                <span className="flex items-center gap-1">
                  <HardDrive className="h-3 w-3" />
                  {formatBytes(meta.archive_size_bytes)}
                </span>
              )}
              <span className="flex items-center gap-1">
                <GitBranch className="h-3 w-3" />
                {snapshot.branch}
              </span>
            </div>

            {/* Language badges for this snapshot */}
            {langEntries.length > 0 && (
              <div className="flex items-center gap-1.5 flex-wrap">
                {langEntries.slice(0, 6).map(([lang, pct]) => (
                  <Badge
                    key={lang}
                    variant="secondary"
                    className="text-[10px] px-1.5 py-0"
                  >
                    {lang} {Math.round(pct * 100)}%
                  </Badge>
                ))}
                {langEntries.length > 6 && (
                  <span className="text-[10px] text-muted-foreground">
                    +{langEntries.length - 6} more
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Action buttons */}
          <div className="flex gap-2 ml-4 shrink-0">
            {!analysis ? (
              <Button
                size="sm"
                variant="outline"
                onClick={() => handleAnalyze(false)}
                disabled={analyzing}
              >
                {analyzing ? (
                  <Loader2 className="mr-2 h-3 w-3 animate-spin" />
                ) : (
                  <Microscope className="mr-2 h-3 w-3" />
                )}
                {analyzing ? "Analyzing..." : "Analyze"}
              </Button>
            ) : (
              <>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setExpanded(!expanded)}
                >
                  {expanded ? (
                    <ChevronUp className="mr-1 h-3 w-3" />
                  ) : (
                    <ChevronDown className="mr-1 h-3 w-3" />
                  )}
                  {expanded ? "Hide" : "Show"} Results
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleAnalyze(true)}
                  disabled={analyzing}
                >
                  {analyzing ? (
                    <Loader2 className="mr-2 h-3 w-3 animate-spin" />
                  ) : (
                    <Microscope className="mr-2 h-3 w-3" />
                  )}
                  Re-Analyze
                </Button>
                <Badge variant="success">Analyzed</Badge>
              </>
            )}
            <Badge variant="success">Ready</Badge>
          </div>
        </div>
      </div>

      {analyzeError && (
        <div className="px-4 pb-3">
          <p className="text-sm text-destructive">{analyzeError}</p>
        </div>
      )}

      {analysis && expanded && <AnalysisResults analysis={analysis} />}

      {/* Generate Tasks Section */}
      {analysis && (
        <div className="border-t px-4 py-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4" />
              <h4 className="text-sm font-semibold">Task Generation Pipeline</h4>
              <span className="text-xs text-muted-foreground">
                6 AI agents + 4-gate validation
              </span>
            </div>
            <div className="flex items-center gap-2">
              {/* Provider Selector */}
              {providers.length > 0 && (
                <select
                  value={selectedProvider}
                  onChange={(e) => setSelectedProvider(e.target.value)}
                  disabled={generating}
                  className="h-8 rounded-md border border-input bg-background px-2 text-xs font-medium focus:outline-none focus:ring-1 focus:ring-ring"
                >
                  {providers.filter((p) => p.configured).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.default_model})
                    </option>
                  ))}
                </select>
              )}
              {generating ? (
                <Button size="sm" variant="destructive" onClick={handleStopGenerate}>
                  <Square className="mr-1 h-3 w-3" />
                  Stop
                </Button>
              ) : pipelineResult ? (
                <Button size="sm" variant="outline" onClick={handleGenerate}>
                  <Play className="mr-1 h-3 w-3" />
                  Re-Generate
                </Button>
              ) : (
                <Button size="sm" onClick={handleGenerate} disabled={!analysis}>
                  <Play className="mr-1 h-3 w-3" />
                  Generate Tasks
                </Button>
              )}
            </div>
          </div>

          {pipelineError && (
            <div className="p-3 rounded-md bg-destructive/10 text-destructive text-sm mb-3">
              <AlertCircle className="inline h-4 w-4 mr-1" />
              {pipelineError}
            </div>
          )}

          {/* Pipeline Progress */}
          {showPipeline && (generating || pipelineResult) && (
            <PipelineProgress
              events={pipelineEvents}
              result={pipelineResult}
              generating={generating}
            />
          )}
        </div>
      )}
    </div>
  );
}

// ── Pipeline Progress Component ─────────────────────────────

const STAGE_LABELS: Record<string, string> = {
  architect: "Architect Agent",
  mmr: "MMR Diversity",
  specifier: "Specifier Agent",
  scorer: "Quality Scorer",
  implementer: "Implementer Agent",
  tester: "Tester Agent",
  validator: "4-Gate Validator",
};

const STAGE_ORDER = ["architect", "mmr", "specifier", "scorer", "implementer", "tester", "validator"];

function PipelineProgress({
  events,
  result,
  generating,
}: {
  events: PipelineEvent[];
  result: PipelineResult | null;
  generating: boolean;
}) {
  const stageStates = useMemo(() => {
    const states: Record<string, { status: string; message: string; progress: number }> = {};
    for (const e of events) {
      states[e.stage] = { status: e.status, message: e.message, progress: e.progress };
    }
    return states;
  }, [events]);

  const latestMessage = events.length > 0 ? events[events.length - 1].message : "";

  return (
    <div className="space-y-3">
      {/* Stage Progress Indicators */}
      <div className="grid grid-cols-7 gap-1">
        {STAGE_ORDER.map((stage) => {
          const state = stageStates[stage];
          let bgClass = "bg-muted";
          let textClass = "text-muted-foreground";
          if (state) {
            if (state.status === "completed") {
              bgClass = "bg-emerald-100 border-emerald-300";
              textClass = "text-emerald-700";
            } else if (state.status === "error") {
              bgClass = "bg-red-100 border-red-300";
              textClass = "text-red-700";
            } else {
              bgClass = "bg-blue-100 border-blue-300 animate-pulse";
              textClass = "text-blue-700";
            }
          }
          return (
            <div
              key={stage}
              className={`rounded-md border p-2 text-center ${bgClass}`}
            >
              <span className={`text-[10px] font-medium ${textClass}`}>
                {STAGE_LABELS[stage] || stage}
              </span>
              {state && state.status !== "completed" && state.status !== "error" && (
                <div className="mt-1">
                  <div className="h-1 bg-white/50 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-blue-500 rounded-full transition-all duration-300"
                      style={{ width: `${Math.round((state.progress || 0) * 100)}%` }}
                    />
                  </div>
                </div>
              )}
              {state?.status === "completed" && (
                <CheckCircle2 className={`h-3 w-3 mx-auto mt-1 ${textClass}`} />
              )}
            </div>
          );
        })}
      </div>

      {/* Current Status */}
      {generating && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>{latestMessage || "Starting pipeline..."}</span>
        </div>
      )}

      {/* Results */}
      {result && <PipelineResults result={result} />}
    </div>
  );
}

// ── Pipeline Results Component ──────────────────────────────

function PipelineResults({ result }: { result: PipelineResult }) {
  const [expandedTask, setExpandedTask] = useState<number | null>(null);

  const certified = result.tasks.filter((t) => t.validation?.certified).length;
  const passed = result.tasks.filter((t) => t.quality_score?.passed).length;

  function handleDownload() {
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `task-packages-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      {/* Summary Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard icon={<Zap className="h-4 w-4" />} label="Tasks Generated" value={result.tasks.length} />
        <StatCard icon={<CheckCircle2 className="h-4 w-4" />} label="Quality Passed" value={`${passed}/${result.tasks.length}`} />
        <StatCard icon={<ShieldCheck className="h-4 w-4" />} label="Certified" value={`${certified}/${result.tasks.length}`} />
        <StatCard icon={<Clock className="h-4 w-4" />} label="Total Time" value={`${result.total_time.toFixed(1)}s`} />
      </div>

      {/* Token Usage */}
      <div className="flex items-center gap-4 text-xs text-muted-foreground">
        <span>Tokens: {(result.token_usage.input_tokens + result.token_usage.output_tokens).toLocaleString()}</span>
        <span>Cost: ${result.token_usage.estimated_cost_usd?.toFixed(4) || "0.00"}</span>
        <Button size="sm" variant="outline" onClick={handleDownload} className="ml-auto h-7">
          <Download className="mr-1 h-3 w-3" />
          Download JSON
        </Button>
      </div>

      {/* Task List */}
      <div className="space-y-2">
        {result.tasks.map((task, i) => (
          <TaskCard
            key={i}
            task={task}
            index={i}
            expanded={expandedTask === i}
            onToggle={() => setExpandedTask(expandedTask === i ? null : i)}
          />
        ))}
      </div>
    </div>
  );
}

// ── Task Card Component ─────────────────────────────────────

function TaskCard({
  task,
  index,
  expanded,
  onToggle,
}: {
  task: TaskPackage;
  index: number;
  expanded: boolean;
  onToggle: () => void;
}) {
  const qPassed = task.quality_score?.passed;
  const certified = task.validation?.certified;
  const skippedValidation = task.validation?.skipped;
  const diffColors: Record<string, string> = {
    easy: "text-emerald-600 bg-emerald-50",
    medium: "text-amber-600 bg-amber-50",
    hard: "text-red-600 bg-red-50",
  };

  return (
    <div className={`rounded-md border ${certified ? "border-emerald-300" : qPassed ? "border-amber-200" : "border-border"}`}>
      {/* Task Header */}
      <div className="p-3 cursor-pointer hover:bg-muted/30" onClick={onToggle}>
        <div className="flex items-center gap-2">
          <span className="text-xs text-muted-foreground font-mono">#{index + 1}</span>
          <span className="font-medium text-sm flex-1">{task.title}</span>
          <Badge className={`text-[10px] ${diffColors[task.difficulty] || ""}`}>
            {task.difficulty}
          </Badge>
          {qPassed ? (
            <Badge variant="success" className="text-[10px]">Quality OK</Badge>
          ) : (
            <Badge variant="secondary" className="text-[10px]">Low Score</Badge>
          )}
          {certified ? (
            <Badge className="text-[10px] bg-emerald-100 text-emerald-700 border-emerald-300">
              <ShieldCheck className="h-3 w-3 mr-0.5" />
              Certified
            </Badge>
          ) : skippedValidation ? (
            <Badge variant="secondary" className="text-[10px]">
              <Shield className="h-3 w-3 mr-0.5" />
              Skipped
            </Badge>
          ) : (
            <Badge className="text-[10px] bg-red-50 text-red-600 border-red-200">
              <ShieldX className="h-3 w-3 mr-0.5" />
              Not Certified
            </Badge>
          )}
          {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </div>
        {!expanded && (
          <p className="text-xs text-muted-foreground mt-1 line-clamp-1">{task.summary}</p>
        )}
      </div>

      {/* Expanded Content */}
      {expanded && (
        <div className="border-t px-3 py-3 bg-muted/20 space-y-3 text-sm">
          <div>
            <p className="text-muted-foreground">{task.summary}</p>
          </div>

          <div className="grid grid-cols-2 gap-2 text-xs">
            <div><span className="text-muted-foreground">Target:</span> <code className="bg-muted px-1 rounded">{task.target_file}:{task.target_name}</code></div>
            <div><span className="text-muted-foreground">Type:</span> {task.extension_type?.replace(/_/g, " ")}</div>
            <div><span className="text-muted-foreground">Est. LOC:</span> {task.estimated_loc}</div>
            <div><span className="text-muted-foreground">Quality:</span> {(task.quality_score?.overall_score || 0).toFixed(2)}</div>
          </div>

          {/* Requirements */}
          {task.requirements?.length > 0 && (
            <div>
              <h5 className="text-xs font-semibold text-muted-foreground mb-1">Requirements</h5>
              <div className="space-y-0.5">
                {task.requirements.slice(0, 6).map((r) => (
                  <div key={r.id} className="flex items-center gap-1 text-xs">
                    <Badge variant={r.priority === "must" ? "destructive" : "secondary"} className="text-[9px] px-1 py-0">{r.priority}</Badge>
                    <span>{r.description}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Implementation Files */}
          {task.implementation?.files?.length > 0 && (
            <div>
              <h5 className="text-xs font-semibold text-muted-foreground mb-1">
                Implementation ({task.implementation.files.length} file{task.implementation.files.length > 1 ? "s" : ""})
              </h5>
              <div className="space-y-0.5">
                {task.implementation.files.map((f, i) => (
                  <div key={i} className="text-xs flex items-center gap-1">
                    <Badge variant={f.action === "create" ? "success" : "secondary"} className="text-[9px] px-1 py-0">
                      {f.action?.toUpperCase()}
                    </Badge>
                    <code className="bg-muted px-1 rounded">{f.path}</code>
                    <span className="text-muted-foreground">({f.content?.split("\n").length || 0} LOC)</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Tests */}
          {(task.tests?.feature_tests?.length > 0 || task.tests?.regression_tests?.length > 0) && (
            <div>
              <h5 className="text-xs font-semibold text-muted-foreground mb-1">
                Tests ({task.tests.feature_tests?.length || 0} feature, {task.tests.regression_tests?.length || 0} regression)
              </h5>
              <div className="space-y-0.5">
                {task.tests.feature_tests?.slice(0, 3).map((t, i) => (
                  <div key={i} className="text-xs flex items-center gap-1">
                    <CheckCircle2 className="h-3 w-3 text-emerald-500" />
                    <code className="bg-muted px-1 rounded">{t.path}</code>
                    {t.description && <span className="text-muted-foreground">— {t.description}</span>}
                  </div>
                ))}
                {task.tests.regression_tests?.slice(0, 2).map((t, i) => (
                  <div key={i} className="text-xs flex items-center gap-1">
                    <Shield className="h-3 w-3 text-blue-500" />
                    <code className="bg-muted px-1 rounded">{t.path}</code>
                    {t.description && <span className="text-muted-foreground">— {t.description}</span>}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Validation Gates */}
          {task.validation && !task.validation.skipped && (
            <div>
              <h5 className="text-xs font-semibold text-muted-foreground mb-1">
                Validation Gates ({task.validation.total_duration_ms}ms)
              </h5>
              <div className="space-y-0.5">
                {task.validation.gates.map((g) => {
                  const gateNames: Record<number, string> = { 1: "Build", 2: "Feature Tests", 3: "Regression", 4: "Differential" };
                  return (
                    <div key={g.gate_number} className="text-xs flex items-center gap-1">
                      {g.passed ? (
                        <CheckCircle2 className="h-3 w-3 text-emerald-500" />
                      ) : (
                        <ShieldX className="h-3 w-3 text-red-500" />
                      )}
                      <span>Gate {g.gate_number} [{gateNames[g.gate_number] || g.gate}]:</span>
                      <span className={g.passed ? "text-emerald-600" : "text-red-600"}>
                        {g.passed ? "PASS" : "FAIL"}
                      </span>
                      <span className="text-muted-foreground">({g.duration_ms}ms)</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
          {task.validation?.skipped && (
            <div className="text-xs text-muted-foreground">
              <Shield className="inline h-3 w-3 mr-1" />
              Validation skipped: {task.validation.skip_reason}
            </div>
          )}

          {/* Skills */}
          {task.skills_tested?.length > 0 && (
            <div className="flex items-center gap-1 flex-wrap">
              <span className="text-xs text-muted-foreground">Skills:</span>
              {task.skills_tested.map((s) => (
                <Badge key={s} variant="outline" className="text-[10px] px-1.5 py-0">{s}</Badge>
              ))}
            </div>
          )}
        </div>
      )}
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

      {/* Language Breakdown */}
      {Object.keys(analysis.language_breakdown).length > 0 && (
        <div className="mb-4">
          <h5 className="text-xs font-semibold text-muted-foreground mb-2">
            Language Breakdown (Parseable Files)
          </h5>
          <div className="flex gap-1.5 flex-wrap">
            {Object.entries(analysis.language_breakdown)
              .sort((a, b) => b[1] - a[1])
              .map(([lang, pct]) => (
                <Badge key={lang} variant="secondary">
                  {lang} {Math.round(pct * 100)}%
                </Badge>
              ))}
          </div>
        </div>
      )}

      {/* Stats Grid */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
        <StatCard
          icon={<FileCode className="h-4 w-4" />}
          label="Total Files"
          value={analysis.total_files}
        />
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
