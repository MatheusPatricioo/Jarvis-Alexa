import logging
import queue
import threading
from collections.abc import Callable, Iterator

from jarvis_agent.domain.audio_clip import AudioClip

logger = logging.getLogger(__name__)

ClipStream = Callable[[], Iterator[AudioClip]]


def merge_audio_sources(streams: list[ClipStream]) -> Iterator[AudioClip]:
    """Listens to every microphone at once (phone, PC mics) and yields clips as they come.

    Each source runs in its own thread; a source that crashes is logged and the others
    keep listening.
    """
    clips: queue.Queue[AudioClip] = queue.Queue()

    def pump(stream: ClipStream) -> None:
        try:
            for clip in stream():
                clips.put(clip)
        except Exception:
            logger.exception("an audio source stopped")

    for stream in streams:
        threading.Thread(target=pump, args=(stream,), daemon=True).start()
    while True:
        yield clips.get()
