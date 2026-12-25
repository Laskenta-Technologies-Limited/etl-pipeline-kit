"""The pipeline runner: extract -> validate -> transform -> load, with metrics and quarantine."""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from .schema import Schema

log = logging.getLogger("etlkit")


@dataclass
class RunReport:
    pipeline: str
    run_id: str
    started_at: str
    seconds: float = 0.0
    extracted: int = 0
    rejected: int = 0
    dropped: int = 0
    loaded: int = 0
    error_counts: dict = field(default_factory=dict)
    status: str = "success"

    def summary(self) -> str:
        top = ", ".join(f"{k} ({v})" for k, v in list(self.error_counts.items())[:5])
        return (f"[{self.pipeline}] {self.status}: extracted {self.extracted}, loaded {self.loaded}, "
                f"rejected {self.rejected}, dropped {self.dropped} in {self.seconds:.2f}s"
                + (f". Top issues: {top}" if top else ""))


class Pipeline:
    def __init__(self, name: str, extract: Callable[[], Iterable[dict]], load, schema: Schema | None = None,
                 transforms: list[Callable] | None = None, batch_size: int = 500,
                 quarantine_path: str | None = None, max_reject_rate: float = 0.2, history_path: str | None = None):
        self.name = name
        self.extract = extract
        self.loader = load
        self.schema = schema
        self.transforms = transforms or []
        self.batch_size = batch_size
        self.quarantine_path = Path(quarantine_path) if quarantine_path else None
        self.max_reject_rate = max_reject_rate
        self.history_path = Path(history_path) if history_path else None

    def run(self) -> RunReport:
        report = RunReport(self.name, uuid.uuid4().hex[:10], datetime.now(timezone.utc).isoformat(timespec="seconds"))
        start = time.perf_counter()
        errors = Counter()
        batch = []
        quarantine = None
        if self.quarantine_path:
            self.quarantine_path.parent.mkdir(parents=True, exist_ok=True)
            quarantine = open(self.quarantine_path, "w", encoding="utf-8")
        if self.schema:
            self.schema.reset()
        self.loader.open()
        try:
            for raw in self.extract():
                report.extracted += 1
                record = raw
                if self.schema:
                    record, problems = self.schema.validate(raw)
                    if problems:
                        report.rejected += 1
                        errors.update(p.split(":")[0] for p in problems)
                        if quarantine:
                            quarantine.write(json.dumps({"record": raw, "errors": problems}, default=str) + "\n")
                        continue
                for t in self.transforms:
                    record = t(record)
                    if record is None:
                        break
                if record is None:
                    report.dropped += 1
                    continue
                batch.append(record)
                if len(batch) >= self.batch_size:
                    report.loaded += self.loader.write(batch)
                    batch = []
            report.loaded += self.loader.write(batch)
            if report.extracted and report.rejected / report.extracted > self.max_reject_rate:
                report.status = "warning: high reject rate"
        except Exception as exc:
            report.status = f"failed: {type(exc).__name__}: {exc}"
            log.exception("pipeline %s failed", self.name)
            raise
        finally:
            self.loader.close()
            if quarantine:
                quarantine.close()
            report.seconds = time.perf_counter() - start
            report.error_counts = dict(errors.most_common())
            self._record_history(report)
            log.info(report.summary())
        return report

    def _record_history(self, report: RunReport):
        if not self.history_path:
            return
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.history_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(report.__dict__) + "\n")
