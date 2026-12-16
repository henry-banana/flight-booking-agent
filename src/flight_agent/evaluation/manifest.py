import hashlib
import importlib.metadata
import json
import random
import re
import subprocess
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import Field

from flight_agent.application.composition import VARIANTS
from flight_agent.domain.models import Record
from flight_agent.environment.scenarios import load_scenario
from flight_agent.harness.limits import ExecutionLimits

PROFILES = {
    "smoke": (("B01", "B05", "B11"), 1),
    "standard": (tuple(f"B{i:02}" for i in range(1, 13)), 5),
    "extended": (tuple(f"B{i:02}" for i in range(1, 21)), 10),
}


class RunKey(Record):
    scenario_id: str = Field(pattern=r"^B(?:0[1-9]|1[0-9]|20)$")
    repetition: int = Field(gt=0)
    variant: str = Field(pattern=r"^(scratch|framework)/(react|plan-execute|hybrid)$")

    def slug(self) -> str:
        return (
            f"{self.scenario_id}-{self.repetition:02}-{self.variant.replace('/', '-')}"
        )


class Manifest(Record):
    experiment_id: str
    created_at: datetime
    offline: bool
    profile: str
    seed: int
    settings: dict[str, Any]
    identity: str
    inputs: dict[str, Any]
    run_order: tuple[RunKey, ...]


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _file_hash(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _revision(package: Path, *args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", "-C", str(package), *args], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None


def build_manifest(
    profile: str,
    settings: dict[str, Any],
    *,
    offline: bool,
    seed: int = 42,
    scenarios: tuple[str, ...] = (),
    variants: tuple[str, ...] = (),
    repetitions: int | None = None,
    concurrency: int = 1,
) -> Manifest:
    if not 1 <= concurrency <= 6 or (not offline and concurrency != 1):
        raise ValueError("Use concurrency 1 for live runs and between 1 and 6 offline")
    cases, default_repetitions = PROFILES[profile]
    cases = tuple(dict.fromkeys(scenarios or cases))
    if any(not re.fullmatch(r"B(?:0[1-9]|1[0-9]|20)", case) for case in cases):
        raise ValueError("Benchmark scenario IDs must be B01 through B20")
    variants = tuple(dict.fromkeys(variants or tuple(map(str, VARIANTS))))
    if not set(variants) <= set(map(str, VARIANTS)):
        raise ValueError("Unknown runtime/pattern pair in benchmark")
    if repetitions is None:
        repetitions = default_repetitions
    if repetitions < 1:
        raise ValueError("Repetitions must be positive")
    inputs = {
        case: digest(load_scenario(case).model_dump(mode="json")) for case in cases
    }
    package = Path(__file__).resolve().parents[1]
    sources = {
        file.relative_to(package).as_posix(): _file_hash(file)
        for file in sorted(package.rglob("*.py"))
    }
    versions: dict[str, str | None] = {}
    for dependency in (
        "flight-agent",
        "langchain",
        "langgraph",
        "langchain-openai",
        "openai",
    ):
        try:
            versions[dependency] = importlib.metadata.version(dependency)
        except importlib.metadata.PackageNotFoundError:
            versions[dependency] = None
    timeout_override = settings.get("timeout_seconds")
    effective_limits = (
        ExecutionLimits(request_timeout=float(timeout_override))
        if isinstance(timeout_override, (int, float))
        and not isinstance(timeout_override, bool)
        else ExecutionLimits()
    )
    metadata = {
        "fixtures": inputs,
        "code": digest(sources),
        "evaluator": _file_hash(Path(__file__).with_name("evaluator.py")),
        "lock": _file_hash(package.parents[1] / "uv.lock"),
        "versions": versions,
        "commit": _revision(package, "rev-parse", "HEAD"),
        "dirty": bool(_revision(package, "status", "--porcelain")),
        "concurrency": concurrency,
        "execution_limits": asdict(effective_limits),
    }
    rng = random.Random(seed)
    groups = [
        (case, repetition) for case in cases for repetition in range(1, repetitions + 1)
    ]
    rng.shuffle(groups)
    order: list[RunKey] = []
    for case, repetition in groups:
        shuffled = list(variants)
        rng.shuffle(shuffled)
        order.extend(
            RunKey(scenario_id=case, repetition=repetition, variant=variant)
            for variant in shuffled
        )
    fingerprint = digest(
        {
            "metadata": metadata,
            "settings": settings,
            "offline": offline,
            "order": [item.model_dump() for item in order],
        }
    )
    return Manifest(
        experiment_id=uuid4().hex[:12],
        created_at=datetime.now(UTC),
        offline=offline,
        profile=profile,
        seed=seed,
        settings=settings,
        identity=fingerprint,
        inputs=metadata,
        run_order=tuple(order),
    )
