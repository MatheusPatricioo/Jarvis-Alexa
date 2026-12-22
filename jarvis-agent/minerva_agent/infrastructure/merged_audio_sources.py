import logging
import queue
import threading
from collections.abc import Callable, Iterator

from minerva_agent.domain.audio_clip import AudioClip

logger = logging.getLogger(__name__)

ClipStream = Callable[[], Iterator[AudioClip]]


class MergedClips:
    """Listens to every microphone at once (phone, PC mics) and hands out clips as they come.

    Each source runs in its own thread, started on the first read; a source that crashes is
    logged and the others keep listening. The voice loop iterates it; while an action on
    that loop waits for a spoken answer, the action reads the next clip itself (ClipChannel).
    """

    def __init__(
        self, streams: list[ClipStream], keep: Callable[[AudioClip], bool] | None = None
    ) -> None:
        self._streams = streams
        self._keep = keep
        self._clips: queue.Queue[AudioClip] = queue.Queue()
        self._start_once = threading.Lock()
        self._started = False

    def __iter__(self) -> Iterator[AudioClip]:
        self._start()
        while True:
            yield self._clips.get()

    def drop_pending(self) -> int:
        dropped = 0
        while True:
            try:
                self._clips.get_nowait()
            except queue.Empty:
                return dropped
            dropped += 1

    def next_clip(self, timeout_s: float) -> AudioClip | None:
        self._start()
        try:
            return self._clips.get(timeout=max(timeout_s, 0.0))
        except queue.Empty:
            return None

    def _start(self) -> None:
        with self._start_once:
            if self._started:
                return
            self._started = True
        for stream in self._streams:
            threading.Thread(target=self._pump, args=(stream,), daemon=True).start()

    def _pump(self, stream: ClipStream) -> None:
        try:
            for clip in stream():
                if self._keep is None or self._keep(clip):
                    self._clips.put(clip)
                else:
                    logger.info("dropped a clip on %s: Minerva was speaking", clip.source)
        except Exception:
            logger.exception("an audio source stopped")


def merge_audio_sources(
    streams: list[ClipStream], keep: Callable[[AudioClip], bool] | None = None
) -> MergedClips:
    return MergedClips(streams, keep)
