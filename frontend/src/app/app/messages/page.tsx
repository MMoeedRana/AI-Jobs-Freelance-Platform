import type { Metadata } from "next";
import { MessageSquare } from "lucide-react";
import { ComingSoon } from "@/components/app/coming-soon";

export const metadata: Metadata = { title: "Messaging" };

export default function Page() {
  return (
    <ComingSoon
      icon={<MessageSquare className="h-5 w-5" />}
      eyebrow="Messaging"
      title="Conversations that"
      accent="stay safe."
      body="Real-time conversations tied to applications and projects, with anti-spam and scam protection."
      phase="Phase 2"
      items={["Real-time chat with read receipts", "Attachments with malware scanning", "Contact details stay private", "Report & block tools"]}
    />
  );
}
