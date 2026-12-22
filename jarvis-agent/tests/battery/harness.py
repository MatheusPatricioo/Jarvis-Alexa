"""The command battery: phrases go through the same path as speech (wake word -> matcher ->
action, or -> AI planner -> action), with only the operating system and the models faked.

Each area adds its own test_<area>.py here with a list of Case. A case states what must
happen; "Minerva stays silent" is never acceptable, so every addressed phrase must end in
an outcome that is either done or failed with a message the owner sees.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.actions.create_project import CreateProjectAction
from minerva_agent.application.actions.free_text import FreeTextAction
from minerva_agent.application.actions.lock_computer import LockComputerAction
from minerva_agent.application.actions.open_app import OpenAppAction
from minerva_agent.application.actions.open_url import OpenUrlAction
from minerva_agent.application.model_router import ModelRouter
from minerva_agent.application.notifying_outcome_listener import NotifyingOutcomeListener
from minerva_agent.application.process_utterance import ProcessUtteranceUseCase
from minerva_agent.areas import ActionArea
from minerva_agent.domain.action import Action
from minerva_agent.domain.command_outcome import CommandOutcome
from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.infrastructure.model_action_planner import (
    ModelActionPlanner,
    default_planner_actions,
)
from minerva_agent.infrastructure.portuguese_command_matcher import PortugueseCommandMatcher
from tests.fakes import (
    DictionaryAppCatalog,
    RecordingAppLauncher,
    RecordingAvatar,
    RecordingOutcomeListener,
    RecordingProjectWorkspace,
    RecordingScreenLocker,
    RecordingUrlOpener,
    ScriptedModel,
)

APPS = {"chrome": "C:/chrome.exe", "spotify": "C:/spotify.exe", "vscode": "C:/code.exe"}


class RecordingNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)


@dataclass
class VoicePath:
    """Everything a battery test looks at after saying a phrase."""

    use_case: ProcessUtteranceUseCase
    model: ScriptedModel
    launcher: RecordingAppLauncher
    urls: RecordingUrlOpener
    locker: RecordingScreenLocker
    outcomes: RecordingOutcomeListener
    notices: RecordingNotifier
    extra: dict[str, object] = field(default_factory=dict)

    def say(
        self, phrase: str, model_reply: str | None = '{"action": "none", "target": ""}'
    ) -> CommandOutcome | None:
        """Says "Minerva, <phrase>". `model_reply` is what the AI answers if it is asked
        (None: the AI is down). Returns the outcome, or None if Minerva ignored it."""
        self.model.reply = model_reply
        self.model.prompts.clear()
        return self.use_case.execute(f"Minerva, {phrase}", "pc-mic-1")

    @property
    def asked_ai(self) -> bool:
        return bool(self.model.prompts)


def build_voice_path(
    areas: Sequence[ActionArea] = (),
    channel_actions: Sequence[Action] = (),
    router: ModelRouter | None = None,
) -> VoicePath:
    """`router`: the real models, for a live run; by default a scripted fake."""
    model = ScriptedModel("local", None)
    launcher, urls, locker = RecordingAppLauncher(), RecordingUrlOpener(), RecordingScreenLocker()
    catalog = DictionaryAppCatalog(APPS)
    allowed: list[Action] = [
        OpenAppAction(catalog, launcher),
        OpenUrlAction(urls),
        CreateProjectAction(RecordingProjectWorkspace()),
        LockComputerAction(locker),
        *(action for area in areas for action in area.actions),
    ]
    router = router or ModelRouter({"local": model}, ["local"], ["local"], ComplexityRule())
    planner = ModelActionPlanner(
        router,
        [
            *default_planner_actions(list(APPS)),
            *(action for area in areas for action in area.planner_actions),
        ],
    )
    free_text = FreeTextAction(planner, ActionRegistry(allowed))
    outcomes, notices = RecordingOutcomeListener(), RecordingNotifier()
    use_case = ProcessUtteranceUseCase(
        wake_word="minerva",
        matcher=PortugueseCommandMatcher(
            list(APPS), [], [], [rule for area in areas for rule in area.phrase_rules]
        ),
        action_registry=ActionRegistry([*allowed, free_text, *channel_actions]),
        listeners=[outcomes, NotifyingOutcomeListener(notices)],
        avatar=RecordingAvatar(),
    )
    return VoicePath(use_case, model, launcher, urls, locker, outcomes, notices)


def assert_not_silent(outcome: CommandOutcome | None, notices: RecordingNotifier) -> None:
    """The owner always hears/sees something: a done action, or a failure message shown."""
    assert outcome is not None, "Minerva ignored a phrase that started with the wake word"
    if outcome.result.status == "failed":
        assert notices.messages, f"failure not shown to the owner: {outcome.result.detail}"
