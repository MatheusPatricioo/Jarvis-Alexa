import tempfile
import unittest
from pathlib import Path

from PIL import Image

from minerva_agent.infrastructure.tray_icon import ICON_SIZE, load_icon_image


class LoadIconImageTest(unittest.TestCase):
    def test_uses_the_picture_from_the_avatar_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "icon.png"
            Image.new("RGB", (300, 300), (255, 0, 0)).save(path)

            image = load_icon_image(path)

        self.assertEqual((ICON_SIZE, ICON_SIZE), image.size)
        self.assertEqual((255, 0, 0, 255), image.getpixel((32, 32)))

    def test_draws_a_dot_when_there_is_no_picture(self) -> None:
        image = load_icon_image(Path("missing/icon.png"))

        self.assertEqual((ICON_SIZE, ICON_SIZE), image.size)
        self.assertEqual((0, 0, 0, 0), image.getpixel((0, 0)))  # transparent corner
