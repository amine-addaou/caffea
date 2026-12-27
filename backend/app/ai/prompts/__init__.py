"""Immutable assistant prompt bundles. Add a new version when instructions change."""

from functools import lru_cache
from importlib.resources import files

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import AIPromptVersion
from app.schemas.phase8 import AgentName, AILocale


class PromptBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    assistant: str
    planner: str
    monetary_guard: str
    locales: dict[AILocale, str] = Field(default_factory=dict)
    agents: dict[AgentName, dict[AILocale, str]] = Field(default_factory=dict)

    def assistant_instruction(
        self, agent: AgentName, locale: AILocale, *, protect_money: bool = False
    ) -> str:
        sections = [self.assistant.format(agent=agent, locale=locale)]
        if self.locales:
            sections.extend((self.locales[locale], self.agents[agent][locale]))
        if protect_money:
            sections.append(self.monetary_guard)
        return "\n".join(sections)

    def planner_instruction(self, locale: AILocale, *, max_tools: int) -> str:
        instruction = self.planner.format(max_tools=max_tools)
        return f"{instruction}\n{self.locales[locale]}" if self.locales else instruction


@lru_cache
def get_prompt_bundle(version: AIPromptVersion) -> PromptBundle:
    resource = files("app.ai.prompts").joinpath(f"{version}.json")
    return PromptBundle.model_validate_json(resource.read_bytes())
