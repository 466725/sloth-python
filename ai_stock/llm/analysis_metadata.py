"""Request-scoped metadata for the AI call that produced an analysis report."""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps


@dataclass
class AnalysisLLMMetadata:
    model: str | None = None
    temperature: float | None = None


_CURRENT: ContextVar[AnalysisLLMMetadata | None] = ContextVar("analysis_llm_metadata", default=None)


def track_analysis_llm[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        token = _CURRENT.set(AnalysisLLMMetadata())
        try:
            return function(*args, **kwargs)
        finally:
            _CURRENT.reset(token)

    return wrapped


def record_analysis_llm(model: str, temperature: float | None) -> None:
    metadata = _CURRENT.get()
    if metadata is not None:
        metadata.model = model
        metadata.temperature = temperature


def current_analysis_llm() -> AnalysisLLMMetadata | None:
    return _CURRENT.get()
