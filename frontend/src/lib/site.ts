/** Single source of truth for brand copy. "Nuvra" is a working title (see blueprint §22). */
export const site = {
  name: "Nuvra",
  tagline: "Careers that flow with you",
  description:
    "Nuvra is an AI-powered jobs and freelancing platform with explainable matching, CV intelligence and human-approved AI workflows.",
  nav: [
    { label: "Find work", href: "/#features" },
    { label: "Hire talent", href: "/#employers" },
    { label: "AI studio", href: "/#agents" },
    { label: "How it works", href: "/#how" },
  ],
} as const;
