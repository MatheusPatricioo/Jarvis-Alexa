import unittest

from minerva_agent.domain.speech import SpokenAudio, speakable


class SpeakableTest(unittest.TestCase):
    def test_drops_markdown_and_reads_links_by_their_text(self) -> None:
        text = "**Pronto**: veja a [documentação](https://x.dev/doc) e `main.py`."

        self.assertEqual("Pronto: veja a documentação e main.py.", speakable(text, 400))

    def test_bare_urls_become_o_link(self) -> None:
        self.assertEqual(
            "abri o link agora", speakable("abri https://youtube.com/watch?v=1 agora", 400)
        )

    def test_long_text_stops_at_the_last_whole_sentence(self) -> None:
        text = "Primeira frase. Segunda frase bem mais longa que passa do limite."

        self.assertEqual("Primeira frase.", speakable(text, 30))

    def test_one_long_sentence_stops_at_a_word(self) -> None:
        self.assertEqual("uma frase sem…", speakable("uma frase sem ponto nenhum", 16))

    def test_only_marks_say_nothing(self) -> None:
        self.assertEqual("", speakable("```\n# **\n", 400))


class SpokenAudioTest(unittest.TestCase):
    def test_duration_from_16_bit_samples(self) -> None:
        self.assertEqual(0.5, SpokenAudio(b"\0\0" * 11_025, 22_050).duration_s)


if __name__ == "__main__":
    unittest.main()
