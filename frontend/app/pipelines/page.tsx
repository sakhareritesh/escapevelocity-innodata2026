"use client";

import { FlaskConical } from "lucide-react";
import {
  Card,
  CardContent,
} from "@/components/ui/card";

export default function PipelinesPage() {
  return (
    <div>
      <div className="mb-8">
        <h1 className="text-3xl font-bold tracking-tight">Pipelines</h1>
        <p className="text-muted-foreground mt-1">
          Task generation pipeline runs.
        </p>
      </div>

      <Card>
        <CardContent className="py-16 text-center">
          <FlaskConical className="h-12 w-12 text-muted-foreground mx-auto mb-4" />
          <h3 className="text-lg font-medium mb-2">Coming in Phase 4</h3>
          <p className="text-muted-foreground">
            The AI pipeline will generate tasks from your repository snapshots.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
