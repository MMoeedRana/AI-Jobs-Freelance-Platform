"""Seed the skills taxonomy (idempotent) and, optionally, clearly-labelled demo listings.

python -m app.scripts.seed            # skills only (safe in every environment)
python -m app.scripts.seed --demo     # + a "Demo" workspace with sample jobs/projects (never in production)
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.ai.prompts import sync_prompts
from app.ai.rag.index import sync_knowledge_base
from app.core.config import get_settings
from app.core.security import utcnow
from app.db.session import dispose_engine, get_sessionmaker
from app.ingestion.catalog import sync_catalog
from app.models import (
    BudgetType,
    EmploymentType,
    Job,
    JobSkill,
    JobStatus,
    Organization,
    OrganizationKind,
    PayPeriod,
    Project,
    ProjectSkill,
    ProjectStatus,
    Seniority,
    Skill,
    VerificationStatus,
    Workplace,
)
from app.services.skills import slugify_skill

# name, category, aliases (lowercase)
SKILLS: list[tuple[str, str, list[str]]] = [
    ("Python", "language", ["py", "python3"]),
    ("JavaScript", "language", ["js", "ecmascript"]),
    ("TypeScript", "language", ["ts"]),
    ("Java", "language", []),
    ("Kotlin", "language", []),
    ("Swift", "language", []),
    ("Go", "language", ["golang"]),
    ("Rust", "language", []),
    ("C#", "language", ["csharp", "c sharp"]),
    ("C++", "language", ["cpp"]),
    ("PHP", "language", []),
    ("Ruby", "language", []),
    ("SQL", "data", ["structured query language"]),
    ("React", "frontend", ["reactjs", "react.js"]),
    ("Next.js", "frontend", ["nextjs", "next"]),
    ("Vue.js", "frontend", ["vue", "vuejs"]),
    ("Angular", "frontend", ["angularjs"]),
    ("Tailwind CSS", "frontend", ["tailwind", "tailwindcss"]),
    ("HTML & CSS", "frontend", ["html", "css", "html5", "css3"]),
    ("Accessibility", "frontend", ["a11y", "wcag"]),
    ("Node.js", "backend", ["node", "nodejs"]),
    ("FastAPI", "backend", []),
    ("Django", "backend", []),
    ("Flask", "backend", []),
    ("Express", "backend", ["expressjs", "express.js"]),
    ("Spring Boot", "backend", ["spring"]),
    (".NET", "backend", ["dotnet", "asp.net"]),
    ("Laravel", "backend", []),
    ("GraphQL", "backend", []),
    ("REST APIs", "backend", ["rest", "restful api", "api design"]),
    ("PostgreSQL", "data", ["postgres", "psql"]),
    ("MySQL", "data", []),
    ("MongoDB", "data", ["mongo"]),
    ("Redis", "data", []),
    ("Elasticsearch", "data", ["elastic", "opensearch"]),
    ("Data Analysis", "data", ["data analytics"]),
    ("Pandas", "data", []),
    ("Power BI", "data", ["powerbi"]),
    ("Tableau", "data", []),
    ("Excel", "data", ["microsoft excel", "spreadsheets"]),
    ("Machine Learning", "ai", ["ml"]),
    ("Deep Learning", "ai", ["dl"]),
    ("PyTorch", "ai", ["torch"]),
    ("TensorFlow", "ai", ["tf"]),
    ("NLP", "ai", ["natural language processing"]),
    ("LLM Applications", "ai", ["llm", "large language models", "genai", "generative ai"]),
    ("RAG", "ai", ["retrieval augmented generation"]),
    ("Computer Vision", "ai", ["cv", "opencv"]),
    ("MLOps", "ai", []),
    ("AWS", "cloud", ["amazon web services"]),
    ("Google Cloud", "cloud", ["gcp"]),
    ("Azure", "cloud", ["microsoft azure"]),
    ("Docker", "devops", ["containers"]),
    ("Kubernetes", "devops", ["k8s"]),
    ("Terraform", "devops", ["iac"]),
    ("CI/CD", "devops", ["github actions", "continuous integration"]),
    ("Linux", "devops", []),
    ("Cybersecurity", "security", ["infosec", "security"]),
    ("Penetration Testing", "security", ["pentesting", "pentest"]),
    ("Flutter", "mobile", []),
    ("React Native", "mobile", []),
    ("iOS Development", "mobile", ["ios"]),
    ("Android Development", "mobile", ["android"]),
    ("UI Design", "design", ["ui"]),
    ("UX Research", "design", ["ux", "user research"]),
    ("Figma", "design", []),
    ("Product Design", "design", []),
    ("Graphic Design", "design", []),
    ("Motion Design", "design", ["animation", "after effects"]),
    ("Product Management", "product", ["pm"]),
    ("Project Management", "business", ["pmp"]),
    ("Agile & Scrum", "business", ["agile", "scrum"]),
    ("Business Analysis", "business", ["ba"]),
    ("Digital Marketing", "marketing", []),
    ("SEO", "marketing", ["search engine optimization"]),
    ("Content Writing", "marketing", ["copywriting", "content"]),
    ("Social Media", "marketing", ["smm"]),
    ("Sales", "business", ["business development", "bd"]),
    ("Customer Support", "business", ["customer service"]),
    ("Accounting", "finance", ["bookkeeping"]),
    ("Financial Analysis", "finance", ["fp&a"]),
    ("Recruiting", "people", ["talent acquisition", "recruitment"]),
    ("Technical Writing", "marketing", ["documentation"]),
    ("Communication", "soft", ["communication skills"]),
    ("Leadership", "soft", ["team leadership"]),
    ("Urdu", "language_spoken", []),
    ("English", "language_spoken", []),
    ("Arabic", "language_spoken", []),
]

DEMO_JOBS = [
    {
        "title": "Frontend Engineer (React / Next.js)",
        "employment_type": EmploymentType.FULL_TIME,
        "workplace": Workplace.REMOTE,
        "location": None,
        "seniority": Seniority.MID,
        "salary": (Decimal(36000), Decimal(54000), PayPeriod.YEAR),
        "skills": ["React", "Next.js", "TypeScript"],
        "nice": ["Accessibility", "Tailwind CSS"],
        "description": (
            "Sample listing for demonstration. You'll build accessible, fast product surfaces with "
            "React and Next.js, partner with design on interaction details, and own features from "
            "spec to release. We value thoughtful code review, measurable performance budgets and "
            "inclusive UI. Expect a 4-step process: intro call, take-home (paid), pairing, and a "
            "values conversation. Salary range is published up-front."
        ),
    },
    {
        "title": "Backend Engineer, Python & PostgreSQL",
        "employment_type": EmploymentType.FULL_TIME,
        "workplace": Workplace.HYBRID,
        "location": "Lahore, Pakistan",
        "seniority": Seniority.SENIOR,
        "salary": (Decimal(450000), Decimal(650000), PayPeriod.MONTH),
        "skills": ["Python", "FastAPI", "PostgreSQL"],
        "nice": ["Redis", "Docker"],
        "description": (
            "Sample listing for demonstration. Design and operate APIs serving thousands of daily "
            "users. You'll model data in PostgreSQL, write async Python with FastAPI, and improve "
            "observability. Hybrid: two office days a week in Lahore. We care about pragmatic "
            "architecture, tests that matter and kind collaboration. Currency shown in PKR per month."
        ),
    },
    {
        "title": "Data Analyst (Power BI)",
        "employment_type": EmploymentType.CONTRACT,
        "workplace": Workplace.REMOTE,
        "location": None,
        "seniority": Seniority.JUNIOR,
        "salary": (Decimal(15), Decimal(25), PayPeriod.HOUR),
        "skills": ["SQL", "Power BI", "Data Analysis"],
        "nice": ["Excel", "Python"],
        "description": (
            "Sample listing for demonstration. Six-month contract turning operational data into "
            "clear dashboards. You'll write SQL, build Power BI reports, and present findings to "
            "non-technical teams. Ideal for early-career analysts who communicate clearly and "
            "enjoy tidy data models. Hourly rate in USD; flexible hours across time zones."
        ),
    },
    {
        "title": "Product Designer",
        "employment_type": EmploymentType.FULL_TIME,
        "workplace": Workplace.ONSITE,
        "location": "Karachi, Pakistan",
        "seniority": Seniority.MID,
        "salary": (Decimal(300000), Decimal(420000), PayPeriod.MONTH),
        "skills": ["Product Design", "Figma", "UX Research"],
        "nice": ["Motion Design", "Accessibility"],
        "description": (
            "Sample listing for demonstration. Shape end-to-end experiences from research to "
            "polished UI. You'll run lightweight user interviews, prototype in Figma, and partner "
            "closely with engineers. Portfolio review focuses on process and reasoning, not just "
            "visuals. On-site in Karachi with a small, supportive product team."
        ),
    },
    {
        "title": "Machine Learning Engineer (LLM applications)",
        "employment_type": EmploymentType.FULL_TIME,
        "workplace": Workplace.REMOTE,
        "location": None,
        "seniority": Seniority.SENIOR,
        "salary": (Decimal(70000), Decimal(95000), PayPeriod.YEAR),
        "skills": ["Python", "LLM Applications", "RAG"],
        "nice": ["PyTorch", "MLOps", "PostgreSQL"],
        "description": (
            "Sample listing for demonstration. Build reliable retrieval-augmented features with "
            "strong evaluation, guardrails and cost controls. You'll design prompts and schemas, "
            "run offline evals, and ship human-in-the-loop workflows. Experience with pgvector or "
            "similar vector stores is a plus. Remote-first with overlap in UTC+5 working hours."
        ),
    },
]

DEMO_PROJECTS = [
    {
        "title": "Landing page redesign in Next.js",
        "budget_type": BudgetType.FIXED,
        "budget": (Decimal(600), Decimal(1200)),
        "duration_weeks": 3,
        "skills": ["Next.js", "Tailwind CSS", "UI Design"],
        "description": (
            "Sample project for demonstration. Rebuild a five-section marketing page from existing "
            "Figma designs with smooth, accessible animations and a 95+ Lighthouse score. Deliverables: "
            "responsive implementation, reusable components and a short handover video."
        ),
    },
    {
        "title": "Data cleanup & dashboard for a retail shop",
        "budget_type": BudgetType.HOURLY,
        "budget": (Decimal(12), Decimal(20)),
        "duration_weeks": 4,
        "skills": ["Excel", "Power BI", "Data Analysis"],
        "description": (
            "Sample project for demonstration. Consolidate two years of sales spreadsheets, fix "
            "inconsistencies, and build a simple Power BI dashboard showing weekly revenue, top "
            "products and stock alerts. Clear documentation required for the owner."
        ),
    },
    {
        "title": "FastAPI integration with a payments sandbox",
        "budget_type": BudgetType.FIXED,
        "budget": (Decimal(400), Decimal(800)),
        "duration_weeks": 2,
        "skills": ["FastAPI", "Python", "REST APIs"],
        "description": (
            "Sample project for demonstration. Add a sandbox payment provider to an existing FastAPI "
            "service with idempotent webhooks, retries and tests. Code review and a short written "
            "runbook are part of the deliverable."
        ),
    },
]


async def seed_skills(db) -> int:
    added = 0
    for name, category, aliases in SKILLS:
        slug = slugify_skill(name)
        existing = await db.scalar(select(Skill).where(Skill.slug == slug))
        if existing:
            existing.category = category
            existing.aliases = sorted(set(existing.aliases) | set(aliases))
            continue
        db.add(Skill(name=name, slug=slug, category=category, aliases=aliases))
        added += 1
    await db.flush()
    return added


async def _skill_ids(db, names: list[str]) -> list:
    rows = await db.scalars(select(Skill).where(Skill.slug.in_([slugify_skill(n) for n in names])))
    return [s.id for s in rows.all()]


async def seed_demo(db) -> None:
    org = await db.scalar(select(Organization).where(Organization.slug == "demo-workspace"))
    if org:
        print("Demo workspace already present — skipping demo listings.")
        return
    org = Organization(
        name="Demo Workspace",
        slug="demo-workspace",
        kind=OrganizationKind.HYBRID,
        verification_status=VerificationStatus.UNVERIFIED,
        description="Sample data for local development and demos. Not a real company.",
        industry="Demo",
        size="1-10",
        location="Remote",
    )
    db.add(org)
    await db.flush()
    now = utcnow()
    for i, spec in enumerate(DEMO_JOBS):
        lo, hi, period = spec["salary"]
        currency = "PKR" if spec["location"] and "Pakistan" in spec["location"] else "USD"
        job = Job(
            organization_id=org.id,
            title=spec["title"],
            description=spec["description"],
            employment_type=spec["employment_type"],
            workplace=spec["workplace"],
            location=spec["location"],
            seniority=spec["seniority"],
            salary_min=lo,
            salary_max=hi,
            currency=currency,
            pay_period=period,
            status=JobStatus.PUBLISHED,
            is_demo=True,
            quality_flags=[],
            published_at=now - timedelta(days=i * 2 + 1),
        )
        db.add(job)
        await db.flush()
        for sid in await _skill_ids(db, spec["skills"]):
            db.add(JobSkill(job_id=job.id, skill_id=sid, required=True))
        for sid in await _skill_ids(db, spec["nice"]):
            db.add(JobSkill(job_id=job.id, skill_id=sid, required=False))
    for i, spec in enumerate(DEMO_PROJECTS):
        lo, hi = spec["budget"]
        p = Project(
            organization_id=org.id,
            title=spec["title"],
            description=spec["description"],
            budget_type=spec["budget_type"],
            budget_min=lo,
            budget_max=hi,
            currency="USD",
            duration_weeks=spec["duration_weeks"],
            status=ProjectStatus.OPEN,
            is_demo=True,
            quality_flags=[],
            published_at=now - timedelta(days=i + 1),
        )
        db.add(p)
        await db.flush()
        for sid in await _skill_ids(db, spec["skills"]):
            db.add(ProjectSkill(project_id=p.id, skill_id=sid))
    print(f"Demo workspace created with {len(DEMO_JOBS)} jobs and {len(DEMO_PROJECTS)} projects.")


async def main(demo: bool) -> None:
    if demo and get_settings().environment == "production":
        raise SystemExit("Refusing to seed demo data in production.")
    async with get_sessionmaker()() as db:
        added = await seed_skills(db)
        print(f"Skills taxonomy ready ({added} new, {len(SKILLS)} total defined).")
        new_sources = await sync_catalog(db)
        print(f"Ingestion catalogue ready ({new_sources} new sources, all pending review).")
        kb = await sync_knowledge_base(db)
        prompts = await sync_prompts(db)
        print(
            f"Knowledge base ready ({kb.created} new, {kb.updated} updated articles; "
            f"{kb.embedded} chunks embedded); {prompts} new prompt versions recorded."
        )
        if demo:
            await seed_demo(db)
        await db.commit()
    await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="also create labelled demo listings")
    asyncio.run(main(parser.parse_args().demo))
