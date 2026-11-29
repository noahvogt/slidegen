# Copyright © 2026 Noah Vogt <noah@noahvogt.com>

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Run from the repo root: python -m unittest discover tests"""

import tempfile
import unittest
from os import path

from cd_scenes import (
    SCENE_FILENAME,
    is_new_scene,
    is_valid_scene,
    parse_scene_file,
    read_scene,
    write_scene,
)

KANZEL = "5"
KLAVIER = "3"
LIED = "lied"


class IsNewSceneTest(unittest.TestCase):
    def test_same_scene_gives_no_marker(self):
        self.assertFalse(is_new_scene(KANZEL, KANZEL))

    def test_other_scene_gives_marker(self):
        self.assertTrue(is_new_scene(KANZEL, KLAVIER))

    def test_every_song_gives_marker(self):
        self.assertTrue(is_new_scene(LIED, LIED))

    def test_no_scene_always_gives_marker(self):
        self.assertTrue(is_new_scene(KANZEL, None))
        self.assertTrue(is_new_scene(None, None))

    def test_unknown_last_scene_gives_marker(self):
        self.assertTrue(is_new_scene(None, KANZEL))


class SundayReplayTest(unittest.TestCase):
    def test_sermon_with_slides_is_one_track(self):
        # scene buttons of 2026-11-29 after the counter started the
        # recording with the piano, True = marker expected
        presses = [
            ("Gottesdienst, Klavier", KLAVIER, False),
            ("Lied", LIED, True),
            ("Gottesdienst", KANZEL, True),
            ("Lied", LIED, True),
            ("Lied", LIED, True),
            ("Gottesdienst", KANZEL, True),
            ("PTZ Kanzel live", KANZEL, False),
            ("Lied", LIED, True),
            ("PPP, Predigt beginnt", KANZEL, True),
            ("Gottesdienst", KANZEL, False),
            ("PPP", KANZEL, False),
            ("Gottesdienst", KANZEL, False),
            ("PTZ Klavier live, Musik", KLAVIER, True),
            ("Gottesdienst, Klavier", KLAVIER, False),
            ("Gottesdienst, Klavier", KLAVIER, False),
            ("Lied", LIED, True),
            ("Gottesdienst", KANZEL, True),
        ]
        last = KLAVIER
        for name, scene, expected in presses:
            self.assertEqual(is_new_scene(last, scene), expected, name)
            last = scene


class SceneFileTest(unittest.TestCase):
    def test_valid_scenes(self):
        self.assertTrue(is_valid_scene("5"))
        self.assertTrue(is_valid_scene("lied"))
        self.assertFalse(is_valid_scene(""))
        self.assertFalse(is_valid_scene("../x"))
        self.assertFalse(is_valid_scene("Kanzel Nah"))

    def test_parse_ignores_garbage(self):
        self.assertEqual(parse_scene_file("5\n"), "5")
        self.assertIsNone(parse_scene_file(""))
        self.assertIsNone(parse_scene_file("5\n3\n"))

    def test_write_read_forget(self):
        with tempfile.TemporaryDirectory() as day_dir:
            self.assertIsNone(read_scene(day_dir))
            write_scene(day_dir, KANZEL)
            self.assertEqual(read_scene(day_dir), KANZEL)
            write_scene(day_dir, LIED)
            self.assertEqual(read_scene(day_dir), LIED)
            write_scene(day_dir, None)
            self.assertFalse(path.exists(path.join(day_dir, SCENE_FILENAME)))
            write_scene(day_dir, None)
            self.assertIsNone(read_scene(day_dir))


if __name__ == "__main__":
    unittest.main()
