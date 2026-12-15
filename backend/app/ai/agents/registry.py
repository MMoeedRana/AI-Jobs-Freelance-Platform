"""Workflow registry: name → typed state, compiled graph, public view and node list."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.ai import tools  # noqa: F401  (registers the tool catalogue)
from app.ai.agents import (
    advisor,
    copilot,
    discovery,
    interview,
    narrator,
    orchestrator,
    proposal,
    shortlist,
    triage,
)


@dataclass(frozen=True)
class Workflow:
    name: str
    label: str
    state: type[BaseModel]
    graph: object
    public: Callable[[BaseModel], dict]
    nodes: list[str]
    max_steps: int | None = None  # None: the global limit (settings.agent_max_steps)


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
        Workflow(
            interview.WORKFLOW,
            "Interview coach",
            interview.InterviewState,
            interview.GRAPH,
            interview.public,
            interview.NODES,
            max_steps=interview.MAX_STEPS,
        ),
        Workflow(
            proposal.WORKFLOW,
            "Proposal assistant",
            proposal.ProposalState,
            proposal.GRAPH,
            proposal.public,
            proposal.NODES,
        ),
        Workflow(
            discovery.WORKFLOW,
            "Job discovery",
            discovery.DiscoveryState,
            discovery.GRAPH,
            discovery.public,
            discovery.NODES,
        ),
        Workflow(
            triage.WORKFLOW,
            "Trust & safety triage",
            triage.TriageState,
            triage.GRAPH,
            triage.public,
            triage.NODES,
        ),
        Workflow(
            narrator.WORKFLOW,
            "Analytics narrator",
            narrator.NarratorState,
            narrator.GRAPH,
            narrator.public,
            narrator.NODES,
        ),
        Workflow(
            orchestrator.WORKFLOW,
            "Ask Nuvra AI",
            orchestrator.OrchestratorState,
            orchestrator.GRAPH,
            orchestrator.public,
            orchestrator.NODES,
        ),
    )
}
