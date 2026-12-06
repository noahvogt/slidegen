#!/usr/bin/env python3

# Copyright © 2024 Noah Vogt <noah@noahvogt.com>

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

import argparse
import sys
from os import path, mkdir, listdir
from shlex import split
from subprocess import Popen
from re import match

import colorama
from PyQt6.QtWidgets import (  # pylint: disable=no-name-in-module
    QApplication,
    QMessageBox,
)

from utils import (
    get_current_yyyy_mm_dd_date,
    make_sure_file_exists,
    get_unix_milis,
    log,
    warn,
    expand_dir,
    InfoMsgBox,
)
from input import get_cachefile_content, validate_cd_record_config
import config as const
from recording import (
    is_valid_cd_record_checkfile,
    mark_end_of_recording,
    ongoing_cd_recording_detected,
    calc_cuesheet_timestamp,
    apply_cd_pauses_in_background,
)
from cd_scenes import is_new_scene, is_valid_scene, read_scene, write_scene


def get_reset_marker(yyyy_mm_dd: str) -> int:
    max_reset = 0
    for file in listdir(path.join(const.CD_RECORD_OUTPUT_BASEDIR, yyyy_mm_dd)):
        if (
            match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]+\.wav$", file)
            and len(file) == 22
        ):
            max_reset = max(int(file[11:18]), max_reset)
    return max_reset + 1


def start_cd_recording() -> None:
    cachefile_content = get_cachefile_content(const.CD_RECORD_CACHEFILE)
    yyyy_mm_dd = get_current_yyyy_mm_dd_date()
    ensure_output_dir_exists(yyyy_mm_dd)
    cd_num = get_reset_marker(yyyy_mm_dd)

    while cachefile_content[1].strip() != "9001":
        filename = path.join(
            const.CD_RECORD_OUTPUT_BASEDIR,
            yyyy_mm_dd,
            f"{yyyy_mm_dd}-{cd_num:0{const.CD_RECORD_FILENAME_ZFILL}}.wav",
        )

        unix_milis = get_unix_milis()

        log(f"starting cd #{cd_num} recording...")
        cmd = 'ffmpeg -y {} -ar 44100 -t {} "{}"'.format(
            const.CD_RECORD_FFMPEG_INPUT_ARGS,
            const.CD_RECORD_MAX_SECONDS,
            filename,
        )
        process = Popen(split(cmd))

        cachefile = expand_dir(const.CD_RECORD_CACHEFILE)
        log("updating active ffmpeg pid")
        try:
            with open(cachefile, mode="w+", encoding="utf-8") as file_writer:
                file_writer.write(cachefile_content[0].strip() + "\n")
                # reset marker to 1
                file_writer.write("1\n")
                file_writer.write(f"{process.pid}\n")
                file_writer.write(f"{unix_milis}\n")
                file_writer.write(f"{unix_milis}\n")
                file_writer.write(f"{cd_num}\n")
        except (FileNotFoundError, PermissionError, IOError) as error:
            app = QApplication
            InfoMsgBox(
                QMessageBox.Icon.Critical,
                "Error",
                "Failed to write to cachefile '{}'. Reason: {}".format(
                    cachefile, error
                ),
            )
            del app
            sys.exit(1)
        fresh_cachefile_content = get_cachefile_content(
            const.CD_RECORD_CACHEFILE
        )
        update_cue_sheet(
            fresh_cachefile_content, yyyy_mm_dd, unix_milis, initial_run=True
        )

        _ = process.communicate()[0]  # wait for subprocess to end
        if process.returncode in [255, 0]:
            apply_cd_pauses_in_background(yyyy_mm_dd, cd_num)
        cachefile_content = get_cachefile_content(const.CD_RECORD_CACHEFILE)
        cd_num += 1
        if process.returncode not in [255, 0]:
            mark_end_of_recording(cachefile_content)
            sys.exit(1)


def ensure_output_dir_exists(date):
    cue_sheet_dir = path.join(expand_dir(const.CD_RECORD_OUTPUT_BASEDIR), date)
    try:
        if not path.exists(cue_sheet_dir):
            mkdir(cue_sheet_dir)
    except (FileNotFoundError, PermissionError, IOError) as error:
        app = QApplication
        InfoMsgBox(
            QMessageBox.Icon.Critical,
            "Error",
            "Failed to create to cue sheet directory '{}'. Reason: {}".format(
                cue_sheet_dir, error
            ),
        )
        del app
        sys.exit(1)


def create_cachefile_for_marker(
    cachefile_content: list,
    yyyy_mm_dd: str,
    unix_milis: int,
    initial_run=False,
) -> None:
    cachefile = expand_dir(const.CD_RECORD_CACHEFILE)
    if initial_run:
        marker = 1
    else:
        marker = int(cachefile_content[1]) + 1
        if marker > 99:
            return

    if (
        not (initial_run)
        and unix_milis - int(cachefile_content[4])
        < const.CD_RECORD_MIN_TRACK_MILIS
    ):
        return

    log("writing cd marker {} to cachefile...".format(marker))
    try:
        with open(cachefile, mode="w+", encoding="utf-8") as file_writer:
            file_writer.write(f"{yyyy_mm_dd}\n")
            file_writer.write(f"{marker}\n")
            if initial_run:
                file_writer.write("000\n")  # fake pid, gets overriden later
                file_writer.write(f"{unix_milis}\n")
            else:
                file_writer.write(f"{cachefile_content[2].strip()}\n")
                file_writer.write(f"{cachefile_content[3].strip()}\n")
            file_writer.write(f"{unix_milis}\n")
            if initial_run:
                # the cd that start_cd_recording() is about to record, so
                # readers never see the number of an already finished cd
                file_writer.write(f"{get_reset_marker(yyyy_mm_dd)}\n")
            else:
                file_writer.write(f"{cachefile_content[5].strip()}\n")
    except (FileNotFoundError, PermissionError, IOError) as error:
        app = QApplication
        InfoMsgBox(
            QMessageBox.Icon.Critical,
            "Error",
            "Failed to write to cachefile '{}'. Reason: {}".format(
                cachefile, error
            ),
        )
        del app
        sys.exit(1)


def update_cue_sheet(
    cachefile_content: list, yyyy_mm_dd: str, unix_milis: int, initial_run=False
) -> None:
    cue_sheet_dir = path.join(
        expand_dir(const.CD_RECORD_OUTPUT_BASEDIR), yyyy_mm_dd
    )
    # use current cachefile data for here cd_num only
    fresh_cachefile_content = get_cachefile_content(const.CD_RECORD_CACHEFILE)
    cd_num = (
        fresh_cachefile_content[5].strip().zfill(const.CD_RECORD_FILENAME_ZFILL)
    )
    cue_sheet_path = path.join(cue_sheet_dir, f"sheet-{cd_num}.cue")
    wave_path = path.join(cue_sheet_dir, f"{yyyy_mm_dd}-{cd_num}.wav")
    if initial_run:
        log("updating cue sheet...")
        try:
            if not path.exists(cue_sheet_dir):
                mkdir(cue_sheet_dir)
            with open(
                cue_sheet_path, mode="w+", encoding="utf-8"
            ) as file_writer:
                file_writer.write(f'FILE "{wave_path}" WAVE\n')
                file_writer.write("  TRACK 01 AUDIO\n")
                file_writer.write("    INDEX 01 00:00:00\n")
        except (FileNotFoundError, PermissionError, IOError) as error:
            app = QApplication
            InfoMsgBox(
                QMessageBox.Icon.Critical,
                "Error",
                "Failed to write to cue sheet file '{}'. Reason: {}".format(
                    cue_sheet_path, error
                ),
            )
            del app
            sys.exit(1)
    else:
        marker = int(cachefile_content[1]) + 1
        if marker > 99:
            warn("An Audio CD can only hold up to 99 tracks.")
            return

        start_milis = int(cachefile_content[3])
        last_track_milis = int(cachefile_content[4])

        diff_to_max_milis = const.CD_RECORD_MAX_SECONDS * 1000 - (
            unix_milis - start_milis
        )
        if (
            not initial_run
            and diff_to_max_milis < const.CD_RECORD_MIN_TRACK_MILIS
        ):
            warn(
                "Tried to set CD Marker too close to maximum time, "
                + "moving backwards in time..."
            )
            unix_milis = (
                unix_milis - const.CD_RECORD_MIN_TRACK_MILIS + diff_to_max_milis
            )

        if unix_milis - last_track_milis < const.CD_RECORD_MIN_TRACK_MILIS:
            warn(
                f"Minimum track length of {const.CD_RECORD_MIN_TRACK_MILIS}"
                + "ms not satisfied, skipping..."
            )
            return

        timestamp = calc_cuesheet_timestamp(start_milis, unix_milis)

        log("updating cue sheet...")
        try:
            with open(
                cue_sheet_path, mode="a", encoding="utf-8"
            ) as file_writer:
                file_writer.write("  TRACK {:02d} AUDIO\n".format(marker))
                file_writer.write(f"    INDEX 01 {timestamp}\n")
        except (FileNotFoundError, PermissionError, IOError) as error:
            app = QApplication
            InfoMsgBox(
                QMessageBox.Icon.Critical,
                "Error",
                "Failed to write to cue sheet file '{}'. Reason: {}".format(
                    cue_sheet_path, error
                ),
            )
            del app
            sys.exit(1)


def set_cd_marker(marker_only: bool = False, scene: str | None = None) -> None:
    cachefile_content = get_cachefile_content(const.CD_RECORD_CACHEFILE)
    yyyy_mm_dd = get_current_yyyy_mm_dd_date()
    unix_milis = get_unix_milis()
    cachefile_and_time_data = (cachefile_content, yyyy_mm_dd, unix_milis)
    day_dir = path.join(expand_dir(const.CD_RECORD_OUTPUT_BASEDIR), yyyy_mm_dd)

    if is_valid_cd_record_checkfile(
        *cachefile_and_time_data[:-1]
    ) and ongoing_cd_recording_detected(cachefile_content):
        last_scene = read_scene(day_dir)
        if is_new_scene(last_scene, scene):
            create_cachefile_for_marker(*cachefile_and_time_data)
            update_cue_sheet(*cachefile_and_time_data)
        else:
            log(f"scene '{scene}' is still live, no new cd marker")
        if scene is not None:
            write_scene(day_dir, scene)
    elif marker_only:
        log("no ongoing cd recording, not starting one (--marker-only)")
    else:
        # start_cd_recording() writes the cue sheet of the new cd itself
        ensure_output_dir_exists(yyyy_mm_dd)
        # a scene from an earlier recording of the day must not suppress
        # the first marker of this one
        write_scene(day_dir, scene)
        create_cachefile_for_marker(*cachefile_and_time_data, initial_run=True)
        start_cd_recording()


def scene_arg(value: str) -> str:
    if not is_valid_scene(value):
        raise argparse.ArgumentTypeError(f"invalid scene '{value}'")
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Set a cd track marker, or start the cd recording "
        + "if none is running."
    )
    parser.add_argument(
        "--marker-only",
        action="store_true",
        help="only set a marker, never start a new recording "
        + "(for the scene buttons)",
    )
    parser.add_argument(
        "--scene",
        type=scene_arg,
        help="stage scene that is live after the button press, e.g. the "
        + "pending_stage_scene state id or 'lied'. A marker is only set "
        + "when it differs from the last one (songs always get one).",
    )
    args = parser.parse_args()
    colorama.init()
    validate_cd_record_config()
    make_sure_file_exists(const.CD_RECORD_CACHEFILE, gui_error_out=True)
    set_cd_marker(marker_only=args.marker_only, scene=args.scene)
