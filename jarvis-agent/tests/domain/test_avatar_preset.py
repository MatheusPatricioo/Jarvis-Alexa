import unittest

from jarvis_agent.domain.avatar_preset import (
    BUILTIN_PRESETS,
    FAMILIES,
    PresetError,
    validate_preset,
)
from jarvis_agent.domain.avatar_state import AvatarState


class ValidatePresetTest(unittest.TestCase):
    def test_missing_fields_take_defaults(self) -> None:
        preset = validate_preset({"name": "Meu"})

        self.assertEqual("holographic", preset["family"])
        self.assertEqual({state.value for state in AvatarState}, set(preset["states"]))  # type: ignore[call-overload]
        self.assertEqual(1, preset["version"])

    def test_numbers_out_of_range_are_clamped_and_whole_ones_rounded(self) -> None:
        preset = validate_preset({"name": "x", "look": {"bloom": 99, "particles": 12.7, "rings": -3}})
        look = preset["look"]
        assert isinstance(look, dict)

        self.assertEqual((2.0, 13, 0), (look["bloom"], look["particles"], look["rings"]))

    def test_unknown_keys_are_dropped(self) -> None:
        preset = validate_preset({"name": "x", "script": "alert(1)", "look": {"onload": "x"}})

        self.assertNotIn("script", preset)
        self.assertNotIn("onload", preset["look"])  # type: ignore[arg-type]

    def test_wrong_types_are_refused_with_the_field_named(self) -> None:
        cases = {
            "family": {"family": "<script>"},
            "colors.primary": {"colors": {"primary": "red; background:url(x)"}},
            "look.bloom": {"look": {"bloom": "1"}},
            "screen.alwaysOnTop": {"screen": {"alwaysOnTop": 1}},
            "look": {"look": [1, 2]},
        }
        for field, data in cases.items():
            with self.subTest(field), self.assertRaises(PresetError) as raised:
                validate_preset({"name": "x", **data})  # type: ignore[dict-item]
            self.assertIn(field, str(raised.exception))

    def test_name_is_required_trimmed_and_cut(self) -> None:
        self.assertEqual("Ultron", validate_preset({"name": "  Ultron\u0000 "})["name"])
        self.assertEqual(40, len(str(validate_preset({"name": "a" * 99})["name"])))
        for name in ("", "   ", None, 3):
            with self.subTest(name), self.assertRaises(PresetError):
                validate_preset({"name": name})

    def test_not_an_object_is_refused(self) -> None:
        with self.assertRaises(PresetError):
            validate_preset(["name"])

    def test_builtins_cover_the_readme_starters_and_every_family_is_known(self) -> None:
        names = {str(preset["name"]) for preset in BUILTIN_PRESETS}
        starters = {"Jarvis Classic", "Ultron", "Samantha", "Circuit", "Membrane", "Shards"}

        self.assertTrue(starters | {"Focus Mode", "Cinema Mode"} <= names)
        self.assertTrue(all(preset["family"] in FAMILIES for preset in BUILTIN_PRESETS))
        self.assertEqual(len(names), len({preset["id"] for preset in BUILTIN_PRESETS}))

    def test_new_options_default_to_the_old_look(self) -> None:
        preset = validate_preset({"name": "Antigo"})

        self.assertEqual(0, preset["look"]["shells"])  # type: ignore[index]
        self.assertEqual({"level": 1, "autoAscend": False, "transition": "instant"}, preset["form"])
        self.assertEqual("bottom-right", preset["screen"]["corner"])  # type: ignore[index]
        self.assertTrue(preset["performance"]["autoReduce"])  # type: ignore[index]

    def test_form_is_clamped_and_its_choices_checked(self) -> None:
        form = validate_preset({"name": "x", "form": {"level": 7, "autoAscend": True}})["form"]
        self.assertEqual({"level": 4, "autoAscend": True, "transition": "instant"}, form)

        for data in ({"form": {"transition": "warp"}}, {"screen": {"corner": "middle"}}, {"form": {"autoAscend": "yes"}}):
            with self.subTest(data), self.assertRaises(PresetError):
                validate_preset({"name": "x", **data})

    def test_builtins_cover_the_ascended_starters(self) -> None:
        names = {str(preset["name"]) for preset in BUILTIN_PRESETS}
        ascended = {
            "Jarvis Ascended", "Ultron Deity", "Samantha Light", "Circuit Godform",
            "Membrane Spirit", "Shards Seraph", "Minimal Halo",
        }  # fmt: skip

        self.assertTrue(ascended <= names)
        levels = [preset["form"]["level"] for preset in BUILTIN_PRESETS if preset["name"] in ascended]  # type: ignore[index]
        self.assertTrue(all(level > 1 for level in levels))
