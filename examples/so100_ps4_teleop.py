#!/usr/bin/env python

# Copyright 2026 The HuggingFace Inc. team. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Drive a calibrated SO-100 follower from a PS4 DualShock controller.

Practice teleop with a side-by-side wrist + overhead preview. For dataset
recording use ``lerobot-record --teleop.type=so100_ps4`` (see SO100_PS4_SETUP.md).

    python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower
    python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower --mode joint
    python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower --no-camera
"""

import argparse
import time
from pathlib import Path

import numpy as np
import pygame

from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.robots.so_follower import SO100Follower, SO100FollowerConfig
from lerobot.teleoperators.so100_ps4.control import BUTTON_TRIANGLE
from lerobot.teleoperators.so100_ps4.teleop_so100_ps4 import SO100PS4Teleop
from lerobot.teleoperators.so100_ps4.configuration_so100_ps4 import SO100PS4TeleopConfig

LOOP_DT = 0.02
PREVIEW_WINDOW = "SO-100 cameras"
PANEL_W = 640
PANEL_H = 480
URDF_PATH = Path(__file__).resolve().parent / "phone_to_so100" / "SO101" / "so101_new_calib.urdf"
# DirectShow exposure for the overhead Innomaker (more negative = darker). Wrist stays auto/default.
DEFAULT_OVERHEAD_EXPOSURE = -7


def _dim_overhead_camera(robot: SO100Follower, exposure: int) -> None:
    """Shorten overhead exposure so a bright desk does not blow out the front view."""
    import cv2

    camera = robot.cameras.get("front")
    cap = getattr(camera, "videocapture", None) if camera is not None else None
    if cap is None or not cap.isOpened():
        return
    # 0.25 = manual on many DirectShow UVC drivers; AUTO_EXPOSURE often reads back as -1.
    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
    cap.set(cv2.CAP_PROP_EXPOSURE, float(exposure))
    cap.set(cv2.CAP_PROP_GAIN, 0.0)
    print(f"Overhead exposure set to {exposure} (lower = darker; --overhead-exposure to tune).")


def _peek_cameras(robot: SO100Follower, cache: dict[str, np.ndarray | None]) -> dict[str, np.ndarray | None]:
    """Read camera frames for preview without aborting on a brief USB stall."""
    frames = dict(cache)
    for key, camera in robot.cameras.items():
        try:
            frames[key] = camera.read_latest(max_age_ms=2000)
        except (TimeoutError, RuntimeError):
            # Keep the last good frame so a slow cam does not stop teleop.
            pass
    return frames


def _resize_rgb(frame: np.ndarray, width: int, height: int) -> np.ndarray:
    if frame.shape[0] == height and frame.shape[1] == width:
        return np.ascontiguousarray(frame)
    # Nearest-neighbor keeps the preview snappy without pulling in OpenCV GUI code.
    y_idx = (np.linspace(0, frame.shape[0] - 1, height)).astype(np.int32)
    x_idx = (np.linspace(0, frame.shape[1] - 1, width)).astype(np.int32)
    return np.ascontiguousarray(frame[y_idx][:, x_idx])


def _blank_panel(label: str, font: pygame.font.Font) -> np.ndarray:
    panel = np.zeros((PANEL_H, PANEL_W, 3), dtype=np.uint8)
    surface = pygame.surfarray.make_surface(panel.swapaxes(0, 1))
    text = font.render(label, True, (200, 200, 200))
    surface.blit(text, (16, 16))
    return pygame.surfarray.array3d(surface).swapaxes(0, 1)


def _show_cameras(
    frames: dict[str, np.ndarray | None],
    mode: str,
    speed: float,
    screen: pygame.Surface | None,
    font: pygame.font.Font,
) -> pygame.Surface:
    order = [("wrist", "wrist"), ("front", "overhead")]
    panels = []
    for key, title in order:
        frame = frames.get(key)
        if frame is None:
            panel = _blank_panel(f"{title}: no frame", font)
        else:
            panel = _resize_rgb(frame, PANEL_W, PANEL_H)
        panels.append((title, panel))

    canvas = np.zeros((PANEL_H, PANEL_W * len(panels), 3), dtype=np.uint8)
    for index, (_, panel) in enumerate(panels):
        canvas[:, index * PANEL_W : (index + 1) * PANEL_W] = panel

    width, height = canvas.shape[1], canvas.shape[0]
    if screen is None or screen.get_size() != (width, height):
        screen = pygame.display.set_mode((width, height))
        pygame.display.set_caption(PREVIEW_WINDOW)

    surface = pygame.image.frombuffer(np.ascontiguousarray(canvas).tobytes(), (width, height), "RGB")
    screen.blit(surface, (0, 0))
    for index, (title, _) in enumerate(panels):
        label = font.render(title, True, (40, 220, 40))
        screen.blit(label, (12 + index * PANEL_W, 10))
    status = font.render(f"{mode}  x{speed:.2f}", True, (40, 220, 40))
    screen.blit(status, (12, height - 32))
    pygame.display.flip()
    return screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM5")
    parser.add_argument("--id", default="my_so100_follower")
    parser.add_argument("--mode", choices=("cartesian", "joint"), default="cartesian")
    parser.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="Starting speed scale. L1 and R1 change it while the arm is running.",
    )
    parser.add_argument(
        "--wrist-camera",
        type=int,
        default=1,
        help="OpenCV index of the wrist camera (gripper view).",
    )
    parser.add_argument(
        "--overhead-camera",
        type=int,
        default=2,
        help="OpenCV index of the overhead / front camera.",
    )
    parser.add_argument("--no-camera", action="store_true", help="Drive without camera previews.")
    parser.add_argument(
        "--overhead-exposure",
        type=int,
        default=DEFAULT_OVERHEAD_EXPOSURE,
        help="DirectShow CAP_PROP_EXPOSURE for the overhead cam (default -7; try -6 brighter, -8 darker).",
    )
    parser.add_argument(
        "--urdf-path",
        type=Path,
        default=URDF_PATH,
        help="Path to so101_new_calib.urdf (cartesian mode).",
    )
    args = parser.parse_args()
    if args.speed <= 0:
        raise SystemExit("--speed must be greater than 0.")

    cameras = {}
    if not args.no_camera:
        cameras = {
            "wrist": OpenCVCameraConfig(
                index_or_path=args.wrist_camera,
                width=640,
                height=480,
                fps=30,
                fourcc="MJPG",
            ),
            "front": OpenCVCameraConfig(
                index_or_path=args.overhead_camera,
                width=640,
                height=480,
                fps=30,
                fourcc="MJPG",
            ),
        }
        print(f"Wrist camera: OpenCV index {args.wrist_camera}")
        print(f"Overhead camera: OpenCV index {args.overhead_camera}")

    teleop = SO100PS4Teleop(
        SO100PS4TeleopConfig(
            id="ps4",
            mode=args.mode,
            speed=args.speed,
            urdf_path=str(args.urdf_path) if args.urdf_path else None,
            dt=LOOP_DT,
        )
    )
    robot = SO100Follower(SO100FollowerConfig(port=args.port, id=args.id, cameras=cameras))
    pygame.font.init()
    font = pygame.font.SysFont("consolas", 22)
    preview_screen = None
    try:
        teleop.connect()
        try:
            robot.connect(calibrate=False)
        except ConnectionError as exc:
            # Common after a crashed run left a cam/COM handle open, or both cams
            # share a USB hub that cannot sustain 640x480 MJPG for two devices.
            raise SystemExit(
                f"{exc}\n"
                "Tip: quit other Python/teleop processes, unplug/replug the cameras, "
                "prefer separate USB controllers, then retry. "
                "Or pass --no-camera to drive without previews."
            ) from exc

        with robot.bus.torque_disabled():
            for motor in robot.bus.motors:
                robot.bus.write("Acceleration", motor, 30)
                robot.bus.write("Maximum_Acceleration", motor, 30)

        camera_cache: dict[str, np.ndarray | None] = {"wrist": None, "front": None}
        if cameras:
            _dim_overhead_camera(robot, args.overhead_exposure)
            print("Showing wrist + overhead previews. Close the window or press Triangle to quit.")
            time.sleep(0.5)  # let exposure and the read threads settle
            camera_cache = _peek_cameras(robot, camera_cache)
            preview_screen = _show_cameras(
                camera_cache, teleop._mode, teleop._speed, preview_screen, font
            )

        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    print("Preview closed, stopping.")
                    return
            if teleop._pad is not None and teleop._pad.get_button(BUTTON_TRIANGLE):
                print("Triangle pressed, stopping.")
                break

            obs = robot.get_observation()
            teleop.sync_from_observation(obs)
            action = teleop.get_action()
            robot.send_action(action)

            if cameras:
                camera_cache = _peek_cameras(robot, camera_cache)
                preview_screen = _show_cameras(
                    camera_cache, teleop._mode, teleop._speed, preview_screen, font
                )
            time.sleep(LOOP_DT)
    finally:
        robot.disconnect()
        teleop.disconnect()


if __name__ == "__main__":
    main()
