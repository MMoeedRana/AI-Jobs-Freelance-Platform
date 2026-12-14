"""Occupation profiles: the domain knowledge behind the synthetic dataset and EDA groupings.

Skill names must exist in the seeded taxonomy (``app.scripts.seed.SKILLS``); a unit test checks it.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Occupation:
    key: str
    family: str
    titles: tuple[str, ...]
    core: tuple[str, ...]  # most postings require most of these
    optional: tuple[str, ...]  # nice-to-have / sometimes required
    blurb: str


OCCUPATIONS: tuple[Occupation, ...] = (
    Occupation(
        "frontend",
        "engineering",
        ("Frontend Engineer", "Frontend Developer", "React Developer", "UI Engineer"),
        ("JavaScript", "TypeScript", "React", "HTML & CSS"),
        ("Next.js", "Tailwind CSS", "Accessibility", "Vue.js", "GraphQL", "Figma"),
        "build responsive web interfaces, component libraries and fast product pages",
    ),
    Occupation(
        "backend",
        "engineering",
        ("Backend Engineer", "Python Developer", "API Engineer", "Software Engineer, Backend"),
        ("Python", "SQL", "REST APIs", "PostgreSQL"),
        ("FastAPI", "Django", "Redis", "Docker", "AWS", "Node.js", "Go"),
        "design APIs, data models and services that stay reliable under load",
    ),
    Occupation(
        "fullstack",
        "engineering",
        ("Full Stack Developer", "Full Stack Engineer", "Web Developer"),
        ("JavaScript", "Node.js", "React", "SQL"),
        ("TypeScript", "Next.js", "PostgreSQL", "MongoDB", "Docker", "Express"),
        "ship features end to end across the browser, API and database",
    ),
    Occupation(
        "mobile",
        "engineering",
        ("Mobile Developer", "Flutter Developer", "Android Developer", "iOS Engineer"),
        ("Flutter", "Android Development", "iOS Development"),
        ("Kotlin", "Swift", "React Native", "REST APIs", "Figma"),
        "build and release mobile apps with smooth, accessible interactions",
    ),
    Occupation(
        "data_analyst",
        "data",
        ("Data Analyst", "BI Analyst", "Reporting Analyst", "Business Intelligence Analyst"),
        ("SQL", "Data Analysis", "Excel"),
        ("Power BI", "Tableau", "Python", "Pandas", "Communication"),
        "turn operational data into dashboards and clear recommendations",
    ),
    Occupation(
        "ml_engineer",
        "data",
        ("Machine Learning Engineer", "ML Engineer", "Data Scientist", "AI Engineer"),
        ("Python", "Machine Learning", "Pandas"),
        ("PyTorch", "TensorFlow", "NLP", "LLM Applications", "MLOps", "SQL", "Deep Learning"),
        "train, evaluate and deploy models that solve real product problems",
    ),
    Occupation(
        "devops",
        "infrastructure",
        ("DevOps Engineer", "Site Reliability Engineer", "Cloud Engineer", "Platform Engineer"),
        ("Linux", "Docker", "CI/CD", "AWS"),
        ("Kubernetes", "Terraform", "Google Cloud", "Azure", "Python", "Go"),
        "automate infrastructure, deployments and monitoring",
    ),
    Occupation(
        "security",
        "infrastructure",
        ("Security Engineer", "Penetration Tester", "Security Analyst"),
        ("Cybersecurity", "Linux", "Penetration Testing"),
        ("Python", "AWS", "Docker", "Communication"),
        "find and fix vulnerabilities before attackers do",
    ),
    Occupation(
        "product_designer",
        "design",
        ("Product Designer", "UI/UX Designer", "UX Designer", "Interaction Designer"),
        ("Figma", "Product Design", "UX Research"),
        ("UI Design", "Accessibility", "Motion Design", "HTML & CSS", "Communication"),
        "research user needs and turn them into clear, usable flows",
    ),
    Occupation(
        "graphic_designer",
        "design",
        ("Graphic Designer", "Visual Designer", "Brand Designer"),
        ("Graphic Design", "Figma"),
        ("Motion Design", "UI Design", "Social Media", "Content Writing"),
        "create brand, campaign and social visuals",
    ),
    Occupation(
        "product_manager",
        "product",
        ("Product Manager", "Associate Product Manager", "Product Owner"),
        ("Product Management", "Agile & Scrum", "Communication"),
        ("Data Analysis", "UX Research", "SQL", "Leadership", "Business Analysis"),
        "own the roadmap, talk to users and align teams around outcomes",
    ),
    Occupation(
        "marketer",
        "marketing",
        ("Digital Marketing Specialist", "Growth Marketer", "SEO Specialist", "Content Marketer"),
        ("Digital Marketing", "SEO", "Content Writing"),
        ("Social Media", "Data Analysis", "Excel", "Graphic Design", "Communication"),
        "grow audiences with content, search and paid campaigns",
    ),
    Occupation(
        "accountant",
        "finance",
        ("Accountant", "Financial Analyst", "Finance Associate"),
        ("Accounting", "Excel", "Financial Analysis"),
        ("Data Analysis", "Power BI", "SQL", "Communication"),
        "keep the books accurate and explain the numbers to decision makers",
    ),
    Occupation(
        "support",
        "operations",
        ("Customer Support Specialist", "Customer Success Associate", "Support Engineer"),
        ("Customer Support", "Communication"),
        ("Excel", "SQL", "Technical Writing", "Sales"),
        "help customers succeed and feed their voice back into the product",
    ),
)

BY_KEY = {o.key: o for o in OCCUPATIONS}

# Typical years of experience per seniority, as (minimum, maximum). Used by features and by the
# synthetic generator. Deliberately overlapping: titles are not strict.
SENIORITY_YEARS: dict[str, tuple[int, int]] = {
    "intern": (0, 1),
    "junior": (0, 2),
    "mid": (2, 5),
    "senior": (5, 10),
    "lead": (7, 15),
    "executive": (10, 30),
}

CITIES: tuple[tuple[str, str], ...] = (
    ("Lahore", "Pakistan"),
    ("Karachi", "Pakistan"),
    ("Islamabad", "Pakistan"),
    ("Rawalpindi", "Pakistan"),
    ("Faisalabad", "Pakistan"),
    ("Dubai", "United Arab Emirates"),
    ("Riyadh", "Saudi Arabia"),
    ("London", "United Kingdom"),
    ("Berlin", "Germany"),
    ("Toronto", "Canada"),
)
