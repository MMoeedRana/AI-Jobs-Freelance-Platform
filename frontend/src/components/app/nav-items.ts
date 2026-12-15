import {
  Bookmark,
  Briefcase,
  Building2,
  Compass,
  Database,
  FileText,
  Handshake,
  LayoutGrid,
  LifeBuoy,
  ListTree,
  type LucideIcon,
  MessageSquare,
  Mic,
  Send,
  Settings,
  ShieldCheck,
  Sparkles,
  UserRound,
  Users,
} from "lucide-react";
import type { User } from "@/lib/api";

export interface NavItem {
  href: string;
  label: string;
  short: string;
  icon: LucideIcon;
  mobile?: boolean;
  badge?: "messages";
}
export interface NavSection {
  label: string;
  items: NavItem[];
}

const dashboard: NavItem = { href: "/app", label: "Dashboard", short: "Home", icon: LayoutGrid, mobile: true };
const messages: NavItem = { href: "/app/messages", label: "Messages", short: "Inbox", icon: MessageSquare, mobile: true, badge: "messages" };
const settings: NavItem = { href: "/app/settings", label: "Settings", short: "Settings", icon: Settings };
const help: NavItem = { href: "/app/help", label: "Help centre", short: "Help", icon: LifeBuoy };
const askAI: NavItem = { href: "/app/ai", label: "Ask Nuvra AI", short: "Ask AI", icon: Sparkles };
const aiActivity: NavItem = { href: "/app/ai/runs", label: "AI activity", short: "AI", icon: ListTree };

const talentSections: NavSection[] = [
  {
    label: "Discover",
    items: [
      dashboard,
      { href: "/app/jobs", label: "Find jobs", short: "Jobs", icon: Briefcase, mobile: true },
      { href: "/app/projects", label: "Freelance projects", short: "Projects", icon: Handshake, mobile: true },
    ],
  },
  {
    label: "Track",
    items: [
      { href: "/app/applications", label: "Applications", short: "Applied", icon: FileText, mobile: true },
      { href: "/app/proposals", label: "Proposals", short: "Proposals", icon: Send },
      { href: "/app/saved", label: "Saved jobs", short: "Saved", icon: Bookmark },
      messages,
    ],
  },
  {
    label: "Grow · AI",
    items: [
      askAI,
      { href: "/app/cv", label: "Resume centre", short: "CV", icon: FileText },
      { href: "/app/interview", label: "Mock interview", short: "Interview", icon: Mic },
      { href: "/app/coach", label: "Career coach", short: "Coach", icon: Compass },
    ],
  },
];

const workspaceItems: NavItem[] = [
  { href: "/app/hiring", label: "Hiring", short: "Hiring", icon: Users, mobile: true },
  { href: "/app/client", label: "Client projects", short: "Projects", icon: Handshake, mobile: true },
  { href: "/app/workspace", label: "Workspace & team", short: "Team", icon: Building2, mobile: true },
];

export function navFor(user: User | null): NavSection[] {
  const staff = user && ["moderator", "admin"].includes(user.platform_role);
  const account: NavSection = {
    label: "Account",
    items: [
      ...(user?.account_type !== "employer" ? [{ href: "/app/profile", label: "My profile", short: "Profile", icon: UserRound }] : []),
      ...(staff
        ? [
            { href: "/app/admin", label: "Moderation", short: "Admin", icon: ShieldCheck },
            { href: "/app/admin/data", label: "Data & ML", short: "Data", icon: Database },
          ]
        : []),
      aiActivity,
      help,
      settings,
    ],
  };
  if (user?.account_type === "employer") {
    return [{ label: "Workspace", items: [dashboard, ...workspaceItems, messages, askAI] }, account];
  }
  const sections = [...talentSections];
  if (user?.organizations.length) sections.splice(2, 0, { label: "Your workspace", items: workspaceItems.map((i) => ({ ...i, mobile: false })) });
  return [...sections, account];
}

export function mobileNav(user: User | null): NavItem[] {
  return navFor(user)
    .flatMap((s) => s.items)
    .filter((i) => i.mobile)
    .slice(0, 5);
}

export function isActive(pathname: string, href: string) {
  if (href === "/app" || href === "/app/ai") return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}
