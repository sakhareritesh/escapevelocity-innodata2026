import type { Metadata } from "next";
import Link from "next/link";
import { Rocket, LayoutDashboard, GitFork, ListTodo, FlaskConical } from "lucide-react";
import "./globals.css";

export const metadata: Metadata = {
  title: "EscapeVelocity",
  description: "Autonomous Coding Task Factory",
};

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/repositories", label: "Repositories", icon: GitFork },
  { href: "/pipelines", label: "Pipelines", icon: FlaskConical },
  { href: "/tasks", label: "Tasks", icon: ListTodo },
];

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-background antialiased">
        <div className="flex min-h-screen">
          {/* Sidebar */}
          <aside className="w-64 border-r bg-card px-4 py-6 flex flex-col">
            <Link href="/" className="flex items-center gap-2 px-2 mb-8">
              <Rocket className="h-6 w-6 text-primary" />
              <span className="text-lg font-bold tracking-tight">
                EscapeVelocity
              </span>
            </Link>

            <nav className="flex flex-col gap-1">
              {NAV_ITEMS.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
                >
                  <item.icon className="h-4 w-4" />
                  {item.label}
                </Link>
              ))}
            </nav>

            <div className="mt-auto pt-4 border-t">
              <p className="px-3 text-xs text-muted-foreground">
                Coding Task Factory v1.0
              </p>
            </div>
          </aside>

          {/* Main content */}
          <main className="flex-1 overflow-auto">
            <div className="container mx-auto px-6 py-8 max-w-6xl">
              {children}
            </div>
          </main>
        </div>
      </body>
    </html>
  );
}
