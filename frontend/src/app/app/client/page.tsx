import type { Metadata } from "next";
import { ClientProjects } from "@/components/hiring/client";

export const metadata: Metadata = { title: "Client projects" };

export default function Page() {
  return <ClientProjects />;
}
