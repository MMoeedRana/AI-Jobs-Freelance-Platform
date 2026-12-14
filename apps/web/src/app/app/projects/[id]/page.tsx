import type { Metadata } from "next";
import { Suspense } from "react";
import { ProjectDetail } from "@/components/market/projects";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Project" };

export default function Page({ params }: PageProps<"/app/projects/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <ProjectDetail id={id} />)}</Suspense>;
}
