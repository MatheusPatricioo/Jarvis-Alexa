import io
import unittest

from minerva_agent.infrastructure.websocket import (
    OP_TEXT,
    WebSocketClosed,
    accept_key,
    encode_frame,
    read_frame,
)


class WebSocketTest(unittest.TestCase):
    def test_accept_key_matches_the_rfc_example(self) -> None:
        self.assertEqual("s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", accept_key("dGhlIHNhbXBsZSBub25jZQ=="))

    def test_frames_carry_their_length_in_the_right_form(self) -> None:
        self.assertEqual(b"\x81\x02hi", encode_frame(b"hi"))
        self.assertEqual(b"\x81\x7e\x01\x00", encode_frame(b"x" * 256)[:4])
        self.assertEqual(b"\x81\x7f", encode_frame(b"x" * 70000)[:2])

    def test_reads_a_masked_frame_from_the_browser(self) -> None:
        mask = b"\x01\x02\x03\x04"
        payload = bytes(byte ^ mask[i % 4] for i, byte in enumerate(b"hello"))
        stream = io.BytesIO(b"\x81\x85" + mask + payload)

        self.assertEqual((OP_TEXT, b"hello"), read_frame(stream))

    def test_a_cut_connection_is_reported(self) -> None:
        with self.assertRaises(WebSocketClosed):
            read_frame(io.BytesIO(b"\x81"))
