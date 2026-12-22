import unittest

from minerva_agent.domain.voiceprint import Voiceprint, cosine_similarity


class VoiceprintTest(unittest.TestCase):
    def test_similarity_ignores_loudness_and_spots_another_direction(self) -> None:
        self.assertAlmostEqual(1.0, cosine_similarity([1, 2, 3], [2, 4, 6]))
        self.assertAlmostEqual(0.0, cosine_similarity([1, 0], [0, 5]))

    def test_average_of_unit_samples_points_between_them(self) -> None:
        voiceprint = Voiceprint.average([[1, 0], [0, 10]], "model.onnx")

        self.assertAlmostEqual(voiceprint.similarity([1, 0]), voiceprint.similarity([0, 1]))
        self.assertEqual("model.onnx", voiceprint.model)

    def test_rejects_silence_and_mismatched_sizes(self) -> None:
        with self.assertRaises(ValueError):
            cosine_similarity([0, 0], [1, 1])
        with self.assertRaises(ValueError):
            cosine_similarity([1, 2], [1, 2, 3])
        with self.assertRaises(ValueError):
            Voiceprint.average([], "m")
