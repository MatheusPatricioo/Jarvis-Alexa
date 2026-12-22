import re

from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command

MARKDOWN = re.compile(r"[*#`]+")
NO_ANSWER_REPLY = "não tenho uma resposta para isso"


class AnswerAction:
    """Says the short answer to a general question ("quanto é 15% de 230").

    The planner's model wrote the answer as the target, in the same call that read the
    phrase; this only makes it fit for speaking.
    """

    name = "answer"

    def execute(self, command: Command) -> ActionResult:
        answer = " ".join(MARKDOWN.sub("", command.target or "").split())
        if not answer:
            return ActionResult.failed(NO_ANSWER_REPLY)
        return ActionResult.reply(answer)
