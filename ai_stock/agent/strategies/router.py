"""Compatibility wrapper for the legacy strategy router import path."""

from ai_stock.agent.skills.router import (
    SkillRouter,
    StrategyRouter,
    _DEFAULT_STRATEGIES,
    _DEFAULT_SKILLS,
)

__all__ = ["SkillRouter", "StrategyRouter", "_DEFAULT_SKILLS", "_DEFAULT_STRATEGIES"]
