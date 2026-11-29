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

"""Decide whether a scene button sets a CD track marker.

The scene buttons pass the stage scene that is live after the press (the
VulcanBoard state ids of pending_stage_scene, e.g. "5" for Kanzel, or
"lied" for a song). A marker is only set when the live scene changes, so
switching between the preacher and the slides keeps the sermon in one
track. Every song is a new track. The last live scene is kept in
scene.txt next to the cue sheets of the day.

Standard library only on purpose, so it stays testable without PyQt5.
"""

from os import path, remove
from re import fullmatch

SCENE_FILENAME = "scene.txt"
# scenes that start a new track even if the previous one was the same
ALWAYS_NEW_SCENES = ("lied",)


def is_valid_scene(scene: str) -> bool:
    return bool(fullmatch(r"[0-9a-z_]{1,20}", scene))


def is_new_scene(last_scene: str | None, scene: str | None) -> bool:
    """True if a marker is due. No scene (e.g. the manual marker button)
    or an unknown last scene always gives a marker."""
    if scene is None or last_scene is None:
        return True
    if scene in ALWAYS_NEW_SCENES:
        return True
    return scene != last_scene


def parse_scene_file(content: str) -> str | None:
    scene = content.strip()
    return scene if is_valid_scene(scene) else None


def read_scene(day_dir: str) -> str | None:
    try:
        with open(
            path.join(day_dir, SCENE_FILENAME), encoding="utf-8"
        ) as file_reader:
            return parse_scene_file(file_reader.read())
    except (FileNotFoundError, PermissionError, IOError):
        return None


def write_scene(day_dir: str, scene: str | None) -> None:
    """Remember the live scene, None forgets it."""
    scene_file = path.join(day_dir, SCENE_FILENAME)
    if scene is None:
        if path.exists(scene_file):
            remove(scene_file)
        return
    with open(scene_file, mode="w", encoding="utf-8") as file_writer:
        file_writer.write(f"{scene}\n")
