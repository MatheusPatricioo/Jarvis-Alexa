import hmac
import logging
import socket
from collections.abc import Iterator

from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.infrastructure.speech_segmenter import SpeechSegmenter

logger = logging.getLogger(__name__)

MAX_TOKEN_LINE = 256
HANDSHAKE_TIMEOUT_S = 5.0
CHUNK_BYTES = 4096


class PhoneAudioSource:
    """Receives the old phone's microphone over the home network.

    The phone (Termux) only listens: it opens a TCP connection, sends the pairing token on
    the first line, then streams raw 16 kHz mono s16le PCM. A connection with a wrong token
    is closed at once. One phone at a time; when it drops, the next connection is accepted.
    The pairing idea comes from Open Ultron's phone link (Apache-2.0).
    """

    def __init__(
        self,
        host: str,
        port: int,
        token: str,
        segmenter: SpeechSegmenter,
        source: str = "phone",
    ) -> None:
        self._token = token.encode()
        self._segmenter = segmenter
        self._source = source
        self._server = socket.create_server((host, port))

    @property
    def port(self) -> int:
        return int(self._server.getsockname()[1])

    def clips(self) -> Iterator[AudioClip]:
        while True:
            try:
                connection, address = self._server.accept()
            except OSError:
                return  # close() was called: stop listening.
            with connection:
                if not self._paired(connection):
                    logger.warning("refused audio from %s: wrong pairing token", address[0])
                    continue
                logger.info("phone microphone connected from %s", address[0])
                yield from self._segmenter.clips(self._chunks(connection), self._source)
                logger.info("phone microphone disconnected")

    def close(self) -> None:
        self._server.close()

    def _paired(self, connection: socket.socket) -> bool:
        connection.settimeout(HANDSHAKE_TIMEOUT_S)
        line = b""
        try:
            while not line.endswith(b"\n") and len(line) <= MAX_TOKEN_LINE:
                byte = connection.recv(1)
                if not byte:
                    return False
                line += byte
        except TimeoutError:
            return False
        connection.settimeout(None)
        return hmac.compare_digest(line.strip(), self._token)

    @staticmethod
    def _chunks(connection: socket.socket) -> Iterator[bytes]:
        try:
            while chunk := connection.recv(CHUNK_BYTES):
                yield chunk
        except ConnectionError:
            return  # Wi-Fi dropped: wait for the phone to reconnect.
