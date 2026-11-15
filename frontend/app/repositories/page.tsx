"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  GitFork,
  Plus,
  Loader2,
  ExternalLink,
  Camera,
  AlertCircle,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  listRepositories,
  createRepository,
  createSnapshot,
  deleteRepository,
  type Repository,
} from "@/lib/api";

export default function RepositoriesPage() {
  const [repos, setRepos] = useState<Repository[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Form state
  const [showForm, setShowForm] = useState(false);
  const [repoUrl, setRepoUrl] = useState("");
  const [repoName, setRepoName] = useState("");
  const [repoBranch, setRepoBranch] = useState("main");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Snapshot loading per repo
  const [snapshotLoading, setSnapshotLoading] = useState<string | null>(null);

  // Delete state
  const [deleteConfirm, setDeleteConfirm] = useState<string | null>(null);
  const [deleteLoading, setDeleteLoading] = useState<string | null>(null);

  const loadRepos = useCallback(async () => {
    try {
      setLoading(true);
      const data = await listRepositories();
      setRepos(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repositories");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRepos();
  }, [loadRepos]);

  async function handleAddRepo(e: React.FormEvent) {
    e.preventDefault();
    if (!repoUrl.trim()) return;

    setSubmitting(true);
    setFormError(null);

    try {
      await createRepository({
        url: repoUrl.trim(),
        name: repoName.trim() || undefined,
        branch: repoBranch.trim() || "main",
      });
      setRepoUrl("");
      setRepoName("");
      setRepoBranch("main");
      setShowForm(false);
      await loadRepos();
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Failed to add repository"
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSnapshot(repoId: string) {
    setSnapshotLoading(repoId);
    try {
      await createSnapshot(repoId);
      await loadRepos();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create snapshot"
      );
    } finally {
      setSnapshotLoading(null);
    }
  }

  async function handleDelete(repoId: string) {
    setDeleteLoading(repoId);
    try {
      await deleteRepository(repoId);
      setDeleteConfirm(null);
      await loadRepos();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to delete repository"
      );
    } finally {
      setDeleteLoading(null);
    }
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Repositories</h1>
          <p className="text-muted-foreground mt-1">
            Register Git repositories to generate coding tasks from.
          </p>
        </div>
        <Button onClick={() => setShowForm(!showForm)}>
          <Plus className="mr-2 h-4 w-4" />
          Add Repository
        </Button>
      </div>

      {/* Add Repository Form */}
      {showForm && (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle className="text-lg">Add Repository</CardTitle>
            <CardDescription>
              Enter a public GitHub repository URL. The repo will be validated
              before registration.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAddRepo} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="text-sm font-medium mb-1.5 block">
                    Repository URL *
                  </label>
                  <Input
                    placeholder="https://github.com/owner/repo"
                    value={repoUrl}
                    onChange={(e) => setRepoUrl(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="text-sm font-medium mb-1.5 block">
                    Display Name
                  </label>
                  <Input
                    placeholder="Auto-detected from URL"
                    value={repoName}
                    onChange={(e) => setRepoName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="text-sm font-medium mb-1.5 block">
                    Default Branch
                  </label>
                  <Input
                    placeholder="main"
                    value={repoBranch}
                    onChange={(e) => setRepoBranch(e.target.value)}
                  />
                </div>
              </div>

              {formError && (
                <div className="flex items-center gap-2 text-sm text-destructive">
                  <AlertCircle className="h-4 w-4" />
                  {formError}
                </div>
              )}

              <div className="flex gap-2">
                <Button type="submit" disabled={submitting}>
                  {submitting && (
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  )}
                  Register Repository
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setShowForm(false)}
                >
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Error */}
      {error && (
        <div className="mb-6 p-4 rounded-md bg-destructive/10 text-destructive text-sm flex items-center gap-2">
          <AlertCircle className="h-4 w-4 flex-shrink-0" />
          {error}
        </div>
      )}

      {/* Repository List */}
      {loading ? (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      ) : repos.length === 0 ? (
        <Card>
          <CardContent className="py-16 text-center">
            <GitFork className="h-12 w-12 text-muted-foreground mx-auto mb-4" />
            <h3 className="text-lg font-medium mb-2">No repositories</h3>
            <p className="text-muted-foreground">
              Click &quot;Add Repository&quot; to register your first repo.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4">
          {repos.map((repo) => (
            <Card key={repo.id}>
              <CardContent className="p-6">
                <div className="flex items-start justify-between">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-3 mb-1">
                      <h3 className="font-semibold text-lg">{repo.name}</h3>
                      <Badge variant="outline">{repo.default_branch}</Badge>
                    </div>

                    <a
                      href={repo.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm text-muted-foreground hover:text-foreground inline-flex items-center gap-1 mb-3"
                    >
                      {repo.url}
                      <ExternalLink className="h-3 w-3" />
                    </a>

                    <div className="flex items-center gap-4 text-sm text-muted-foreground">
                      {Object.keys(repo.languages).length > 0 && (
                        <div className="flex gap-1.5">
                          {Object.entries(repo.languages)
                            .slice(0, 3)
                            .map(([lang, pct]) => (
                              <Badge key={lang} variant="secondary">
                                {lang} {Math.round(pct * 100)}%
                              </Badge>
                            ))}
                        </div>
                      )}
                      <span>
                        {repo.snapshot_count} snapshot
                        {repo.snapshot_count !== 1 ? "s" : ""}
                      </span>
                    </div>
                  </div>

                  <div className="flex gap-2 ml-4">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleSnapshot(repo.id)}
                      disabled={snapshotLoading === repo.id}
                    >
                      {snapshotLoading === repo.id ? (
                        <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      ) : (
                        <Camera className="mr-2 h-4 w-4" />
                      )}
                      Snapshot
                    </Button>
                    <Link href={`/repositories/${repo.id}`}>
                      <Button variant="outline" size="sm">
                        View
                      </Button>
                    </Link>
                    {deleteConfirm === repo.id ? (
                      <div className="flex gap-1">
                        <Button
                          variant="destructive"
                          size="sm"
                          onClick={() => handleDelete(repo.id)}
                          disabled={deleteLoading === repo.id}
                        >
                          {deleteLoading === repo.id ? (
                            <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                          ) : null}
                          Confirm
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setDeleteConfirm(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    ) : (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setDeleteConfirm(repo.id)}
                        className="text-destructive hover:text-destructive hover:bg-destructive/10"
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    )}
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
