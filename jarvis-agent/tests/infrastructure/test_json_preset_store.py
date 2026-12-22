import json
import tempfile
import unittest
from pathlib import Path

from minerva_agent.domain.avatar_preset import DEFAULT_PRESET_ID, PresetError
from minerva_agent.infrastructure.json_preset_store import JsonPresetStore


class JsonPresetStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "avatar-presets.json"

    def test_own_presets_and_the_active_one_survive_a_restart(self) -> None:
        store = JsonPresetStore(self.path)
        created = store.create({"name": "Meu Ultron", "family": "shards"})
        store.update(str(created["id"]), {"name": "Meu Ultron 2", "family": "iris"})
        store.set_active(str(created["id"]))

        again = JsonPresetStore(self.path)

        self.assertEqual("Meu Ultron 2", again.active()["name"])
        self.assertEqual("iris", again.active()["family"])

    def test_builtins_cannot_be_changed_or_deleted(self) -> None:
        store = JsonPresetStore(self.path)
        for change in (lambda: store.update(DEFAULT_PRESET_ID, {"name": "x"}), lambda: store.delete(DEFAULT_PRESET_ID)):
            with self.subTest(change), self.assertRaises(PresetError):
                change()

    def test_deleting_the_active_preset_falls_back_to_the_default(self) -> None:
        store = JsonPresetStore(self.path)
        created = store.create({"name": "Temp"})
        store.set_active(str(created["id"]))
        store.delete(str(created["id"]))

        self.assertEqual(DEFAULT_PRESET_ID, store.active_id())

    def test_spoken_names_match_without_accents_or_case(self) -> None:
        store = JsonPresetStore(self.path)
        store.create({"name": "Música Calma"})

        self.assertEqual("Música Calma", store.find_by_name("musica calma")["name"])  # type: ignore[index]
        self.assertEqual("Ultron", store.find_by_name("ultron")["name"])  # type: ignore[index]
        self.assertEqual("Focus Mode", store.find_by_name("focus")["name"])  # type: ignore[index]
        self.assertIsNone(store.find_by_name("banana"))

    def test_a_broken_file_is_kept_aside_and_the_store_starts_clean(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")

        store = JsonPresetStore(self.path)

        self.assertEqual(DEFAULT_PRESET_ID, store.active_id())
        self.assertTrue(self.path.with_suffix(".bad.json").is_file())

    def test_stored_presets_are_validated_again_when_loaded(self) -> None:
        bad = {"active": "user:x", "presets": [{"id": "user:x", "name": "x", "look": {"bloom": 50}}, {"id": "builtin:fake", "name": "y"}]}
        self.path.write_text(json.dumps(bad), encoding="utf-8")

        store = JsonPresetStore(self.path)

        self.assertEqual(2.0, store.active()["look"]["bloom"])  # type: ignore[index]
        self.assertIsNone(store.get("builtin:fake"))
