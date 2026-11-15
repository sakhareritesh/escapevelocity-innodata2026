"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { GitFork, FlaskConical, ListChecks, CheckCircle2, ArrowRight } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { healthCheck, listRepositories, type Repository } from "@/lib/api";

interface Stats {
  repositories: number;
  apiStatus: "connected" | "disconnected" | "checking";
}

export default function DashboardPage() {
  const [stats, setStats] = useState<Stats>({
    repositories: 0,
    apiStatus: "checking",
  });
  const [repos, setRepos] = useState<Repository[]>([]);

  useEffect(() => {
    async function load() {
      try {
        await healthCheck();
        const repoList = await listRepositories();
        setRepos(repoList);
        setStats({
          repositories: repoList.length,
          apiStatus: "connected",
        });
      } catch {
        setStats((prev) => ({ ...prev, apiStatus: "disconnected" }));
      }
    }
    load();
  }, []);

  return (
    <div>
      <div className="mb-8">
        <h1 className="text-3xl font-bold tracking-tight">Dashboard</h1>
        <p className="text-muted-foreground mt-1">
          Turn any codebase into validated, testable coding tasks.
        </p>
      </div>

      {/* Stats grid */}
      <div className="grid gap-4 md:grid-cols-4 mb-8">
        <StatCard
          title="API Status"
          value={stats.apiStatus === "connected" ? "Online" : stats.apiStatus === "checking" ? "..." : "Offline"}
          icon={<CheckCircle2 className={`h-4 w-4 ${stats.apiStatus === "connected" ? "text-emerald-500" : "text-red-500"}`} />}
        />
        <StatCard
          title="Repositories"
          value={String(stats.repositories)}
          icon={<GitFork className="h-4 w-4 text-muted-foreground" />}
        />
        <StatCard
          title="Pipeline Runs"
          value="0"
          icon={<FlaskConical className="h-4 w-4 text-muted-foreground" />}
        />
        <StatCard
          title="Certified Tasks"
          value="0"
          icon={<ListChecks className="h-4 w-4 text-muted-foreground" />}
        />
      </div>

      {/* Quick actions */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Get Started</CardTitle>
        </CardHeader>
        <CardContent>
          {repos.length === 0 ? (
            <div className="text-center py-8">
              <GitFork className="h-12 w-12 text-muted-foreground mx-auto mb-4" />
              <h3 className="text-lg font-medium mb-2">No repositories yet</h3>
              <p className="text-muted-foreground mb-4">
                Register a GitHub repository to start generating coding tasks.
              </p>
              <Link href="/repositories">
                <Button>
                  Add Repository
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Button>
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              {repos.slice(0, 5).map((repo) => (
                <Link
                  key={repo.id}
                  href={`/repositories/${repo.id}`}
                  className="flex items-center justify-between p-3 rounded-md border hover:bg-accent transition-colors"
                >
                  <div>
                    <p className="font-medium">{repo.name}</p>
                    <p className="text-sm text-muted-foreground">{repo.url}</p>
                  </div>
                  <div className="text-sm text-muted-foreground">
                    {repo.snapshot_count} snapshot{repo.snapshot_count !== 1 ? "s" : ""}
                  </div>
                </Link>
              ))}
              <Link href="/repositories">
                <Button variant="outline" className="w-full mt-2">
                  View All Repositories
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Button>
              </Link>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function StatCard({
  title,
  value,
  icon,
}: {
  title: string;
  value: string;
  icon: React.ReactNode;
}) {
  return (
    <Card>
      <CardContent className="p-6">
        <div className="flex items-center justify-between mb-2">
          <p className="text-sm font-medium text-muted-foreground">{title}</p>
          {icon}
        </div>
        <p className="text-2xl font-bold">{value}</p>
      </CardContent>
    </Card>
  );
}
