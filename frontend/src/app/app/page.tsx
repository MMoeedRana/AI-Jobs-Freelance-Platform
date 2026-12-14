import { Suspense } from "react";
import { Dashboard } from "@/components/app/dashboard";

export default function DashboardPage() {
  return (
    <Suspense>
      <Dashboard />
    </Suspense>
  );
}
