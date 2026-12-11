"""Path-confined persistence for improvement plans, proposals, runs, and memory."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from mcai.build.redaction import redact_build_output
from mcai.config.secrets import redact_mapping
from mcai.errors import ImprovementError

from .models import (
    ExperimentRecord,
    ImprovementPlan,
    ImprovementProposal,
    ImprovementRun,
)

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_MAX_RECORD_BYTES = 10_000_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _validate_id(value: str, kind: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ImprovementError(f"invalid {kind} id: {value!r}")
    return value


def _redact_data(value: Any, env: Mapping[str, str]) -> Any:
    if isinstance(value, Mapping):
        redacted = redact_mapping(value)
        return {key: _redact_data(item, env) for key, item in redacted.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_data(item, env) for item in value]
    if isinstance(value, str):
        return redact_build_output(value, env)
    return value


class ImprovementRepository:
    """Store improvement records under the selected project only."""

    def __init__(
        self,
        project_root: str | Path,
        root: str | Path = ".mcai/improve",
        *,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.project_root = Path(project_root).expanduser().resolve()
        if not self.project_root.is_dir():
            raise ImprovementError(f"project directory does not exist: {project_root}")
        raw_root = Path(root).expanduser()
        self.root = (
            raw_root.resolve()
            if raw_root.is_absolute()
            else (self.project_root / raw_root).resolve()
        )
        if not self.root.is_relative_to(self.project_root):
            raise ImprovementError("improve.experiment_root must stay inside the project")
        self.env = os.environ if env is None else env
        self.plans_root = self.root / "plans"
        self.proposals_root = self.root / "proposals"
        self.runs_root = self.root / "runs"
        self.experiments_root = self.root / "experiments"

    def new_id(self, prefix: str) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        candidate = f"{prefix}-{stamp}"
        counter = 1
        while (self.root / f"{prefix}s" / candidate).exists():
            candidate = f"{prefix}-{stamp}-{counter}"
            counter += 1
        return candidate

    def save_plan(self, plan: ImprovementPlan) -> str:
        plan_id = _validate_id(plan.plan_id, "plan")
        directory = self.plans_root / plan_id
        data = plan.to_dict()
        understanding = data.get("understanding")
        if isinstance(understanding, dict):
            for excerpt in understanding.get("code_excerpts", []):
                if isinstance(excerpt, dict):
                    excerpt["content"] = ""
                    excerpt["truncated"] = True
        self._write_json(directory / "plan.json", data, redact=False)
        self._write_text(directory / "plan.md", plan.to_markdown())
        return self._relative(directory / "plan.json")

    def load_plan(self, plan_id: str) -> ImprovementPlan:
        plan_id = _validate_id(plan_id, "plan")
        data = self._read_json(self.plans_root / plan_id / "plan.json")
        try:
            return ImprovementPlan.from_dict(data)
        except (TypeError, ValueError) as exc:
            raise ImprovementError(f"improvement plan is malformed: {plan_id}: {exc}") from exc

    def save_proposal(self, proposal: ImprovementProposal) -> str:
        proposal_id = _validate_id(proposal.proposal_id, "proposal")
        directory = self.proposals_root / proposal_id
        self._write_json(directory / "proposal.json", proposal.to_dict(), redact=False)
        self._write_text(directory / "proposal.md", proposal.to_markdown())
        self._write_text(directory / "proposal.diff", proposal.to_diff())
        return self._relative(directory / "proposal.json")

    def load_proposal(self, proposal_id: str) -> ImprovementProposal:
        proposal_id = _validate_id(proposal_id, "proposal")
        data = self._read_json(self.proposals_root / proposal_id / "proposal.json")
        try:
            return ImprovementProposal.from_dict(data)
        except (TypeError, ValueError) as exc:
            raise ImprovementError(
                f"improvement proposal is malformed: {proposal_id}: {exc}"
            ) from exc

    def save_run(self, run: ImprovementRun) -> str:
        run_id = _validate_id(run.run_id, "run")
        directory = self.runs_root / run_id
        self._write_json(
            directory / "run.json",
            _redact_data(run.to_dict(), self.env),
            redact=False,
        )
        self._write_text(
            directory / "run.md",
            redact_build_output(run.to_markdown(), self.env),
        )
        return self._relative(directory / "run.json")

    def load_run(self, run_id: str | None = None) -> ImprovementRun:
        selected = run_id or self.latest_run_id()
        if selected is None:
            raise ImprovementError("no improvement runs found")
        selected = _validate_id(selected, "run")
        data = self._read_json(self.runs_root / selected / "run.json")
        try:
            return ImprovementRun.from_dict(data)
        except (TypeError, ValueError) as exc:
            raise ImprovementError(f"improvement run is malformed: {selected}: {exc}") from exc

    def latest_run_id(self) -> str | None:
        if not self.runs_root.is_dir():
            return None
        candidates = sorted(
            (
                item.name
                for item in self.runs_root.iterdir()
                if item.is_dir() and (item / "run.json").is_file()
            ),
            reverse=True,
        )
        return candidates[0] if candidates else None

    def save_experiment(self, record: ExperimentRecord) -> str:
        experiment_id = _validate_id(record.experiment_id, "experiment")
        directory = self.experiments_root / experiment_id
        self._write_json(
            directory / "experiment.json",
            _redact_data(record.to_dict(), self.env),
            redact=False,
        )
        self._write_text(
            directory / "experiment.md",
            redact_build_output(record.to_markdown(), self.env),
        )
        return self._relative(directory / "experiment.json")

    def load_experiment(self, experiment_id: str) -> ExperimentRecord:
        experiment_id = _validate_id(experiment_id, "experiment")
        data = self._read_json(self.experiments_root / experiment_id / "experiment.json")
        try:
            return ExperimentRecord.from_dict(data)
        except (TypeError, ValueError) as exc:
            raise ImprovementError(
                f"experiment record is malformed: {experiment_id}: {exc}"
            ) from exc

    def list_experiments(self, limit: int = 10) -> tuple[ExperimentRecord, ...]:
        if limit <= 0:
            raise ImprovementError("history limit must be positive")
        if not self.experiments_root.is_dir():
            return ()
        records: list[ExperimentRecord] = []
        for directory in sorted(
            (item for item in self.experiments_root.iterdir() if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        ):
            if not (directory / "experiment.json").is_file():
                continue
            try:
                records.append(self.load_experiment(directory.name))
            except ImprovementError:
                continue
            if len(records) >= limit:
                break
        return tuple(records)

    def find_similar(
        self,
        goal: str,
        *,
        loader: str = "",
        minecraft_version: str = "",
        limit: int = 5,
    ) -> tuple[ExperimentRecord, ...]:
        if limit <= 0:
            return ()
        goal_terms = _terms(goal)
        scored: list[tuple[float, str, ExperimentRecord]] = []
        for record in self.list_experiments(limit=200):
            terms = _terms(record.goal)
            overlap = len(goal_terms & terms)
            if not overlap and not (
                loader and loader == record.loader
                and minecraft_version
                and minecraft_version == record.minecraft_version
            ):
                continue
            score = float(overlap)
            if loader and loader == record.loader:
                score += 0.5
            if minecraft_version and minecraft_version == record.minecraft_version:
                score += 0.5
            scored.append((score, record.created_at, record))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return tuple(item[2] for item in scored[:limit])

    def _relative(self, path: Path) -> str:
        return path.relative_to(self.project_root).as_posix()

    def _write_json(self, path: Path, data: Any, *, redact: bool) -> None:
        if redact:
            data = _redact_data(data, self.env)
        self._write_text(path, json.dumps(data, indent=2, sort_keys=True) + "\n")

    def _write_text(self, path: Path, text: str) -> None:
        encoded = text.encode("utf-8")
        if len(encoded) > _MAX_RECORD_BYTES:
            raise ImprovementError(f"improvement record is too large to save: {path}")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f".{path.name}.mcai-{os.getpid()}.tmp")
            temporary.write_bytes(encoded)
            os.replace(temporary, path)
        except OSError as exc:
            raise ImprovementError(f"cannot write improvement record {path}: {exc}") from exc

    def _read_json(self, path: Path) -> dict[str, Any]:
        try:
            if path.stat().st_size > _MAX_RECORD_BYTES:
                raise ImprovementError(f"improvement record is too large to read: {path}")
            data = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ImprovementError(f"cannot read improvement record {path}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ImprovementError(f"improvement record is invalid JSON {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ImprovementError(f"improvement record is not a JSON object: {path}")
        return data


def _terms(text: str) -> set[str]:
    return {
        item
        for item in re.split(r"[^a-z0-9_]+", text.casefold())
        if len(item) >= 3
    }
