from __future__ import annotations

import re
import uuid

from sqlalchemy import any_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Skill


def slugify_skill(name: str) -> str:
    s = name.strip().lower().replace("+", "-plus").replace("#", "-sharp").replace(".", "-dot-")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:80] or "skill"


def clean_name(name: str) -> str:
    return re.sub(r"\s+", " ", name).strip()[:80]


async def resolve_skills(db: AsyncSession, names: list[str], *, create: bool = True) -> list[Skill]:
    """Map free-text skill names to taxonomy rows (by name, slug or alias)."""
    out: list[Skill] = []
    seen: set[uuid.UUID] = set()
    for raw in names:
        name = clean_name(raw)
        if not name:
            continue
        low = name.lower()
        skill = await db.scalar(
            select(Skill).where(
                or_(
                    func.lower(Skill.name) == low,
                    Skill.slug == slugify_skill(name),
                    any_(Skill.aliases) == low,
                )
            )
        )
        if skill is None and create:
            skill = Skill(name=name, slug=slugify_skill(name), category="other", aliases=[])
            db.add(skill)
            await db.flush()
        if skill is not None and skill.id not in seen:
            seen.add(skill.id)
            out.append(skill)
    return out
