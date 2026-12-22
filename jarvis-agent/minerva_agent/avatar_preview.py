"""Shows the avatar going through every state, with a fake voice, without microphones or
Whisper: for trying presets and drawings. The Studio opens next to it.

python -m minerva_agent.avatar_preview
"""

import itertools
import math
import time
import webbrowser

from dotenv import load_dotenv

from minerva_agent.application.avatar_hub import AvatarHub
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.infrastructure.avatar_server import AvatarServer
from minerva_agent.infrastructure.json_preset_store import JsonPresetStore
from minerva_agent.infrastructure.voice_config import (
    AGENT_DIRECTORY,
    DEFAULT_AVATAR_DIRECTORY,
)
from minerva_agent.infrastructure.windows_monitors import list_monitors

SECONDS_PER_STATE = 4.0
TALKING = (AvatarState.LISTENING, AvatarState.SPEAKING)


def main() -> None:
    load_dotenv()
    hub = AvatarHub(reply_hold_s=0, error_hold_s=0)
    server = AvatarServer(
        hub,
        JsonPresetStore(AGENT_DIRECTORY / "avatar-presets.json"),
        DEFAULT_AVATAR_DIRECTORY,
        AGENT_DIRECTORY / "avatar-exports",
        monitors=lambda: [monitor.to_json() for monitor in list_monitors()],
        port=0,
    )
    server.start()
    print(f"avatar em {server.url} · studio em {server.studio_url} (Ctrl+C para sair)")
    webbrowser.open(server.url)
    webbrowser.open(server.studio_url)
    try:
        for state in itertools.cycle(AvatarState):
            hub.show(state)
            start = time.monotonic()
            while (elapsed := time.monotonic() - start) < SECONDS_PER_STATE:
                talking = state in TALKING
                hub.level(abs(math.sin(elapsed * 9)) * 0.8 if talking else 0.0)
                time.sleep(0.05)
    except KeyboardInterrupt:
        server.close()


if __name__ == "__main__":
    main()
