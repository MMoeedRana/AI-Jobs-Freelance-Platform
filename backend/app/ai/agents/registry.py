"""Workflow registry: name → typed state, compiled graph, public view and node list."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.ai import tools  # noqa: F401  (registers the tool catalogue)
from app.ai.agents import advisor, copilot, shortlist


@dataclass(frozen=True)
class Workflow:
    name: str
    label: str
    state: type[BaseModel]
    graph: object
    public: Callable[[BaseModel], dict]
    nodes: list[str]


WORKFLOWS: dict[str, Workflow] = {
    w.name: w
    for w in (
        Workflow(
            advisor.WORKFLOW,
            "Career assistant",
            advisor.AdvisorState,
            advisor.GRAPH,
            advisor.public,
            advisor.NODES,
        ),
        Workflow(
            copilot.WORKFLOW,
            "Application copilot",
            copilot.CopilotState,
            copilot.GRAPH,
            copilot.public,
            copilot.NODES,
        ),
        Workflow(
            shortlist.WORKFLOW,
            "Shortlist assistant",
            shortlist.ShortlistState,
            shortlist.GRAPH,
            shortlist.public,
            shortlist.NODES,
        ),
    )
}
