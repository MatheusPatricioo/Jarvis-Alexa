"""Shows the avatar cycling through its states, without microphones or Whisper.

For checking a new drawing: python -m jarvis_agent.avatar_preview [folder]
"""

import itertools
import sys
import time
import webbrowser
from pathlib import Path

from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.infrastructure.avatar_server import AvatarServer
from jarvis_agent.infrastructure.held_avatar_state import HeldAvatarState
from jarvis_agent.infrastructure.voice_config import DEFAULT_AVATAR_DIRECTORY

SECONDS_PER_STATE = 3.0


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_AVATAR_DIRECTORY
    avatar = HeldAvatarState(speaking_hold_s=0)
    server = AvatarServer(avatar.current, directory)
    server.start()
    print(f"avatar de {directory} em {server.url} (Ctrl+C para sair)")
    webbrowser.open(server.url)
    try:
        for state in itertools.cycle(AvatarState):
            avatar.show(state)
            time.sleep(SECONDS_PER_STATE)
    except KeyboardInterrupt:
        server.close()


if __name__ == "__main__":
    main()
