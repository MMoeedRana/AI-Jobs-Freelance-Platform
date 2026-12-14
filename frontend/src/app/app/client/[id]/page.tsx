import type { Metadata } from "next";
import { Suspense } from "react";
import { ClientProject } from "@/components/hiring/client";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Project proposals" };

export default function Page({ params }: PageProps<"/app/client/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <ClientProject id={id} />)}</Suspense>;
}
