import type { Metadata } from "next";
import { Suspense } from "react";
import { AppShell } from "@/components/app/app-shell";

export const metadata: Metadata = { title: "Dashboard", robots: { index: false, follow: false } };

function ShellFallback() {
  return <div className="min-h-svh" aria-busy="true" />;
}

export default function AppLayout({ children }: LayoutProps<"/app">) {
  // The shell reads the pathname; on dynamic [id] routes that is request data, so it streams behind Suspense.
  return (
    <Suspense fallback={<ShellFallback />}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
