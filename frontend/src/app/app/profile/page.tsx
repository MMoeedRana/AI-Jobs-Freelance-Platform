import type { Metadata } from "next";
import { ProfileEditor } from "@/components/market/profile-editor";

export const metadata: Metadata = { title: "My profile" };

export default function Page() {
  return <ProfileEditor />;
}
