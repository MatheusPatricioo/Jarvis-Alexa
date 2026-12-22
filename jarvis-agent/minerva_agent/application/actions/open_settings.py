from dataclasses import dataclass

from minerva_agent.application.ports import UrlOpener
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import UrlOpenError
from minerva_agent.domain.phrase import normalize_phrase


@dataclass(frozen=True)
class SettingsPage:
    words: tuple[str, ...]
    """Any of these in the spoken topic (normalized) picks this page."""
    uri: str
    title: str
    hint: str
    """What the owner toggles there; "{app}" is the app they named, if any."""


# Order matters: "privacidade do microfone" must hit the microphone before anything else.
PAGES = (
    SettingsPage(("microfone",), "ms-settings:privacy-microphone", "de privacidade do microfone",
                 "ative o acesso ao microfone{for_app}"),
    SettingsPage(("camera", "webcam"), "ms-settings:privacy-webcam", "de privacidade da câmera",
                 "ative o acesso à câmera{for_app}"),
    SettingsPage(("localizacao",), "ms-settings:privacy-location", "de localização",
                 "ative a localização{for_app}"),
    SettingsPage(("notificac",), "ms-settings:notifications", "de notificações",
                 "ligue ou desligue as notificações{for_app}"),
    SettingsPage(("padrao", "padroes"), "ms-settings:defaultapps", "de aplicativos padrão",
                 "escolha o aplicativo padrão{for_app}"),
    SettingsPage(("bluetooth",), "ms-settings:bluetooth", "de Bluetooth",
                 "ligue o Bluetooth ou adicione um dispositivo"),
    SettingsPage(("wi fi", "wifi", "wireless", "rede"), "ms-settings:network-wifi", "de Wi-Fi",
                 "escolha a rede Wi-Fi"),
    SettingsPage(("som", "audio", "alto falante", "fone"), "ms-settings:sound", "de som",
                 "escolha a saída e a entrada de áudio"),
    SettingsPage(("tela", "video", "monitor", "resolucao", "brilho"), "ms-settings:display",
                 "de tela", "ajuste a resolução, a escala e o brilho"),
    SettingsPage(("atualizac", "update"), "ms-settings:windowsupdate",
                 "do Windows Update", "veja se há atualizações"),
)  # fmt: skip


def find_page(topic: str) -> SettingsPage | None:
    padded = f" {normalize_phrase(topic)}"
    return next((p for p in PAGES if any(f" {word}" in padded for word in p.words)), None)


class OpenSettingsAction:
    """target: the settings topic as spoken ("som", "privacidade do microfone"...); text: the
    app the owner wants to give a permission to, if any. Only opens the page: the owner
    flips the switch, since Windows keeps app permissions for the user to decide."""

    name = "open_settings"

    def __init__(self, opener: UrlOpener) -> None:
        self._opener = opener

    def execute(self, command: Command) -> ActionResult:
        topic = (command.target or "").strip()
        page = find_page(topic) if topic else None
        if topic and page is None:
            return ActionResult.failed(f"não conheço as configurações de '{topic}'")
        try:
            self._opener.open(page.uri if page else "ms-settings:")
        except UrlOpenError as error:
            return ActionResult.failed(f"não consegui abrir as configurações ({error})")
        if page is None:
            return ActionResult.reply("Abri as configurações do Windows.")
        for_app = f" para o {command.text}" if command.text else ""
        return ActionResult.reply(
            f"Abri as configurações {page.title}: {page.hint.format(for_app=for_app)}."
        )
