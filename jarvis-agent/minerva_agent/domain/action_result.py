from dataclasses import dataclass

STATUS_DONE = "done"
STATUS_FAILED = "failed"


@dataclass(frozen=True)
class ActionResult:
    status: str
    detail: str
    shown: bool = False
    """The detail is an answer for the owner (weather, time...), not just a log line."""
    remembered: bool = True
    """False for a guardrail block: the blocked phrase must not become context for the next
    one, or every follow-up would be blocked again."""

    @classmethod
    def done(cls, detail: str) -> "ActionResult":
        return cls(STATUS_DONE, detail)

    @classmethod
    def reply(cls, answer: str) -> "ActionResult":
        """Done, and the answer is shown to the owner."""
        return cls(STATUS_DONE, answer, shown=True)

    @classmethod
    def blocked(cls, reply: str) -> "ActionResult":
        """A guardrail said no: the reply is spoken and the exchange is forgotten."""
        return cls(STATUS_DONE, reply, shown=True, remembered=False)

    @classmethod
    def failed(cls, detail: str) -> "ActionResult":
        return cls(STATUS_FAILED, detail)
