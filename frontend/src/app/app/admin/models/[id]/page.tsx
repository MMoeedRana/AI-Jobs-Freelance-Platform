import type { Metadata } from "next";
import { Suspense } from "react";
import { ModelDetailPage } from "@/components/market/data-admin";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Model version" };

export default function Page({ params }: PageProps<"/app/admin/models/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <ModelDetailPage id={id} />)}</Suspense>;
}
