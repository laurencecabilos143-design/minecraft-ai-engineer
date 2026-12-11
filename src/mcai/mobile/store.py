"""Path-confined persistence for mobile proposal decisions."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Mapping

from mcai.build.redaction import redact_build_output
from mcai.errors import MobileError

from .models import DecisionRecord

_MAX_STORE_BYTES = 1_000_000
_MAX_DECISIONS = 500


class MobileStore:
    """Keep operator proposal decisions under the configured project only."""

    def __init__(
        self,
        project_root: str | Path,
        state_root: str | Path = ".mcai/mobile",
        *,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.project_root = Path(project_root).expanduser().resolve()
        if not self.project_root.is_dir():
            raise MobileError(f"project directory does not exist: {project_root}")
        raw = Path(state_root).expanduser()
        self.root = (
            raw.resolve()
            if raw.is_absolute()
            else (self.project_root / raw).resolve()
        )
        if not self.root.is_relative_to(self.project_root):
            raise MobileError("mobile.state_root must stay inside the project")
        self.env = os.environ if env is None else env
        self.decisions_path = self.root / "decisions.json"

    def load_decisions(self) -> dict[str, DecisionRecord]:
        if not self.decisions_path.is_file():
            return {}
        try:
            if self.decisions_path.stat().st_size > _MAX_STORE_BYTES:
                raise MobileError("mobile decision store is too large")
            data = json.loads(self.decisions_path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise MobileError(f"cannot read mobile decision store: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise MobileError(f"mobile decision store is invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise MobileError("mobile decision store is not a JSON object")
        records: dict[str, DecisionRecord] = {}
        for key, value in data.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                continue
            record = DecisionRecord.from_dict(value)
            if (
                record.proposal_id == key
                and record.decision in {"approved", "rejected"}
            ):
                records[key] = record
        return records

    def save_decision(self, record: DecisionRecord) -> None:
        if record.decision not in {"approved", "rejected"}:
            raise MobileError("proposal decision must be approved or rejected")
        records = self.load_decisions()
        record = DecisionRecord(
            proposal_id=record.proposal_id,
            decision=record.decision,
            decided_at=record.decided_at,
            note=redact_build_output(record.note, self.env)[:500],
            experiment_id=record.experiment_id,
        )
        records[record.proposal_id] = record
        if len(records) > _MAX_DECISIONS:
            keep = sorted(
                records.values(), key=lambda item: item.decided_at, reverse=True
            )[:_MAX_DECISIONS]
            records = {item.proposal_id: item for item in keep}
        payload = {
            key: value.to_dict()
            for key, value in sorted(records.items())
        }
        self.root.mkdir(parents=True, exist_ok=True)
        self._write_atomic(self.decisions_path, json.dumps(payload, indent=2, sort_keys=True))

    @staticmethod
    def _write_atomic(path: Path, text: str) -> None:
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary = handle.name
                handle.write(text)
            os.replace(temporary, path)
            os.chmod(path, 0o600)
        except OSError as exc:
            if temporary:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
            raise MobileError(f"cannot write mobile decision store: {exc}") from exc
