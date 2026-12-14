from dataclasses import dataclass

STATUS_DONE = "done"
STATUS_FAILED = "failed"


@dataclass(frozen=True)
class ActionResult:
    status: str
    detail: str

    @classmethod
    def done(cls, detail: str) -> "ActionResult":
        return cls(STATUS_DONE, detail)

    @classmethod
    def failed(cls, detail: str) -> "ActionResult":
        return cls(STATUS_FAILED, detail)
