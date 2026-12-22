import logging
from collections.abc import Callable, Mapping, Sequence

from minerva_agent.application.ports import TextModel
from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.domain.errors import PlannerUnavailableError

logger = logging.getLogger(__name__)


class ModelRouter:
    """Asks the models in order until one gives a usable reply.

    The order depends on the complexity rule. A model that fails, or whose reply the caller
    cannot use (including its own "escalate"), hands the request to the next one.
    """

    def __init__(
        self,
        models: Mapping[str, TextModel],
        simple_order: Sequence[str],
        complex_order: Sequence[str],
        rule: ComplexityRule,
    ) -> None:
        unknown = sorted({*simple_order, *complex_order} - models.keys())
        if unknown:
            raise ValueError(f"unknown models in the order: {', '.join(unknown)}")
        if not simple_order or not complex_order:
            raise ValueError("each model order needs at least one model")
        self._models = models
        self._simple_order = list(simple_order)
        self._complex_order = list(complex_order)
        self._rule = rule

    def ask[T](
        self, task: str, request: str, system: str, prompt: str, read: Callable[[str], T | None]
    ) -> T | None:
        """`read` turns a reply into a result, or None to pass it on.

        Returns None when every model that answered was passed on; raises
        PlannerUnavailableError when no model answered at all.
        """
        complex_request = self._rule.is_complex(task, request)
        order = self._complex_order if complex_request else self._simple_order
        answered = False
        for name in order:
            try:
                reply = self._models[name].complete(system, prompt)
            except PlannerUnavailableError:
                logger.warning("model %s failed on %s, trying the next one", name, task)
                continue
            answered = True
            result = read(reply)
            if result is not None:
                logger.info("model %s answered %s (complex=%s)", name, task, complex_request)
                return result
            logger.info("model %s passed %s on", name, task)
        if not answered:
            raise PlannerUnavailableError(f"no model answered {task}: {', '.join(order)}")
        return None
