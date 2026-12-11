"""Bounded autonomous improvement planning, proposals, and experiment memory."""

from .evaluation import VisualEvaluator
from .loop import ImprovementService
from .models import (
    CodeExcerpt,
    ExperimentRecord,
    FeatureSummary,
    FileChange,
    ImprovementPlan,
    ImprovementProposal,
    ImprovementRun,
    ProjectUnderstanding,
    ResearchSummary,
    VisualEvaluation,
)
from .planner import ImprovementPlanner
from .proposal import (
    ImprovementProposalGenerator,
    apply_proposal,
    review_proposal,
    rollback_backups,
)
from .repository import ImprovementRepository

__all__ = [
    "CodeExcerpt",
    "ExperimentRecord",
    "FeatureSummary",
    "FileChange",
    "ImprovementPlan",
    "ImprovementPlanner",
    "ImprovementProposal",
    "ImprovementProposalGenerator",
    "ImprovementRepository",
    "ImprovementRun",
    "ImprovementService",
    "ProjectUnderstanding",
    "ResearchSummary",
    "VisualEvaluation",
    "VisualEvaluator",
    "apply_proposal",
    "review_proposal",
    "rollback_backups",
]
