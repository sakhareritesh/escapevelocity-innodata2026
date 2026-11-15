"use client";

import { ListChecks } from "lucide-react";
import {
  Card,
  CardContent,
} from "@/components/ui/card";

export default function TasksPage() {
  return (
    <div>
      <div className="mb-8">
        <h1 className="text-3xl font-bold tracking-tight">Task Packages</h1>
        <p className="text-muted-foreground mt-1">
          Generated and validated coding tasks.
        </p>
      </div>

      <Card>
        <CardContent className="py-16 text-center">
          <ListChecks className="h-12 w-12 text-muted-foreground mx-auto mb-4" />
          <h3 className="text-lg font-medium mb-2">Coming in Phase 4-5</h3>
          <p className="text-muted-foreground">
            Certified task packages will appear here after pipeline runs complete.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
