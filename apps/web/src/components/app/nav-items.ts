import {
  Bookmark,
  Briefcase,
  FileText,
  Handshake,
  LayoutGrid,
  MessageSquare,
  Mic,
  Settings,
  Compass,
} from "lucide-react";

export const appNav = [
  { href: "/app", label: "Dashboard", short: "Home", icon: LayoutGrid, mobile: true },
  { href: "/app/jobs", label: "Find jobs", short: "Jobs", icon: Briefcase, mobile: true },
  { href: "/app/projects", label: "Freelance projects", short: "Projects", icon: Handshake, mobile: true },
  { href: "/app/cv", label: "AI CV analysis", short: "CV", icon: FileText, mobile: true },
  { href: "/app/interview", label: "Mock interview", short: "Interview", icon: Mic, mobile: false },
  { href: "/app/coach", label: "Career coach", short: "Coach", icon: Compass, mobile: false },
  { href: "/app/saved", label: "Saved", short: "Saved", icon: Bookmark, mobile: false },
  { href: "/app/messages", label: "Messages", short: "Inbox", icon: MessageSquare, mobile: true },
  { href: "/app/settings", label: "Settings", short: "Settings", icon: Settings, mobile: false },
] as const;

export function isActive(pathname: string, href: string) {
  return href === "/app" ? pathname === "/app" : pathname.startsWith(href);
}
