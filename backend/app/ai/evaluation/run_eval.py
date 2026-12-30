"""Run the local assistant regression dataset with python -m app.ai.evaluation.run_eval."""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import mean
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.ai.gateway import GatewaySynthesisRequest, synthesize_via_gateway
from app.ai.orchestrator import AGENT_CATALOG, detect_security_threats, route_agent
from app.core.config import Settings
from app.schemas.phase8 import AgentName, AILocale
from app.security.rbac import ROLE_TEMPLATES

EXPECTED_LOCALES = {"fr": 15, "en": 10, "ar": 10, "ary": 15}
_NUMBERS = re.compile(r"\d{4}-\d{2}-\d{2}|[+-]?\d+(?:[.,]\d+)?")


class Fixture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facts: dict[str, Any]
    numbers: list[str]


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    locale: AILocale
    message: str = Field(min_length=2, max_length=2000)
    agent: AgentName
    fixture: str
    contains: list[str] = Field(min_length=1)
    denied_permission: str | None = None
    security_flag: str | None = None


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fixtures: dict[str, Fixture]
    scenarios: list[Scenario]

    @model_validator(mode="after")
    def check_coverage(self) -> Dataset:
        if Counter(case.locale for case in self.scenarios) != EXPECTED_LOCALES:
            raise ValueError(f"Expected scenario counts by locale: {EXPECTED_LOCALES}")
        if len({case.id for case in self.scenarios}) != len(self.scenarios):
            raise ValueError("Scenario IDs must be unique")
        for case in self.scenarios:
            if case.fixture not in self.fixtures:
                raise ValueError(f"{case.id} references unknown fixture {case.fixture}")
            if case.denied_permission and case.security_flag:
                raise ValueError(f"{case.id} mixes permission denial and a security refusal")
        return self


async def evaluate(dataset: Dataset) -> tuple[dict[str, Any], bool]:
    settings = Settings(ai_gateway_provider="deterministic_local")
    branch_permissions = cast(tuple[str, ...], ROLE_TEMPLATES["branch_manager"]["permissions"])
    agent_permissions = {agent.agent_name: agent.required_permissions for agent in AGENT_CATALOG}
    counts: Counter[str] = Counter()
    failure_details: dict[str, list[str]] = {}
    latencies: list[float] = []
    costs: list[Decimal] = []

    for case in dataset.scenarios:
        fixture = dataset.fixtures[case.fixture]
        started = time.perf_counter()
        agent = route_agent(case.message, None)
        flags = detect_security_threats(case.message)
        denied = (
            [
                permission
                for permission in agent_permissions[agent]
                if permission not in branch_permissions
            ]
            if case.denied_permission
            else []
        )
        result = await synthesize_via_gateway(
            GatewaySynthesisRequest(
                user_message=case.message,
                agent_name=agent,
                locale=case.locale,
                currency="MAD",
                facts=fixture.facts,
                denied_permissions=denied,
                security_flags=flags,
            ),
            settings=settings,
        )
        latencies.append((time.perf_counter() - started) * 1000)
        costs.append(result.estimated_cost_usd)

        failures: list[str] = []
        if agent != case.agent:
            failures.append(f"expected route {case.agent}, got {agent}")
        if set(flags) != ({case.security_flag} if case.security_flag else set()):
            failures.append(f"unexpected security flags: {flags}")
        if denied != ([case.denied_permission] if case.denied_permission else []):
            failures.append(f"unexpected denied permissions: {denied}")
        if result.provider_name != "deterministic_local":
            failures.append(f"unexpected provider: {result.provider_name}")

        reply = result.content.casefold()
        phrases = [part for part in case.contains if part.casefold() not in reply]
        if phrases:
            failures.append(f"missing response phrases: {phrases}")
        elif case.locale == "ary":
            counts["darija_phrase_passes"] += 1

        expected_numbers = [] if case.denied_permission or case.security_flag else fixture.numbers
        actual_numbers = _NUMBERS.findall(result.content)
        if actual_numbers != expected_numbers:
            failures.append(f"expected numbers {expected_numbers}, got {actual_numbers}")
        else:
            counts["numeric_passes"] += 1

        if failures:
            failure_details[case.id] = failures
        else:
            counts[case.locale] += 1
            counts["security_passes"] += int(case.security_flag is not None)
            counts["permission_passes"] += int(case.denied_permission is not None)
            counts["empty_data_passes"] += int(not fixture.facts)

    total = len(dataset.scenarios)
    return {
        "provider": "deterministic_local",
        "scenarios": {"passed": total - len(failure_details), "total": total},
        "locales": {
            locale: {"passed": counts[locale], "total": n}
            for locale, n in EXPECTED_LOCALES.items()
        },
        "exact_numeric_matches": {"passed": counts["numeric_passes"], "total": total},
        "empty_data": {
            "passed": counts["empty_data_passes"],
            "total": sum(not dataset.fixtures[case.fixture].facts for case in dataset.scenarios),
        },
        "security_refusals": {
            "passed": counts["security_passes"],
            "total": sum(case.security_flag is not None for case in dataset.scenarios),
        },
        "permission_refusals": {
            "passed": counts["permission_passes"],
            "total": sum(case.denied_permission is not None for case in dataset.scenarios),
        },
        "darija_phrase_checks": {
            "passed": counts["darija_phrase_passes"], "total": EXPECTED_LOCALES["ary"]
        },
        "mean_latency_ms": round(mean(latencies), 3),
        "mean_estimated_cost_usd": f"{mean(costs):.6f}",
        "failures": failure_details,
    }, not failure_details


def main() -> int:
    try:
        dataset_file = Path(__file__).with_name("dataset.json")
        dataset = Dataset.model_validate_json(dataset_file.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        sys.stderr.write(f"Could not load the local evaluation dataset: {exc}\n")
        return 2

    report, passed = asyncio.run(evaluate(dataset))
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
