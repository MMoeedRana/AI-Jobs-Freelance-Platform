import type { Metadata } from "next";
import { WorkspaceSettings } from "@/components/hiring/workspace";

export const metadata: Metadata = { title: "Workspace" };

export default function Page() {
  return <WorkspaceSettings />;
}
