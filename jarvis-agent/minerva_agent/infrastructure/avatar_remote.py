from minerva_agent.infrastructure.avatar_server import AvatarServer


class AvatarRemote:
    """The avatar as voice commands see it: the running server's window and presets."""

    def __init__(self, server: AvatarServer) -> None:
        self._server = server

    def show(self) -> None:
        self._server.window.show()

    def hide(self) -> None:
        self._server.window.hide()

    def open_studio(self) -> None:
        self._server.window.open_studio()

    def use_preset(self, spoken_name: str) -> str | None:
        preset = self._server.store.find_by_name(spoken_name)
        if preset is None:
            return None
        self._server.activate(str(preset["id"]))
        return str(preset["name"])

    def set_form(self, level: int) -> None:
        self._server.hub.set_form(level)
