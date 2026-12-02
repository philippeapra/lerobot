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

"""PS4 DualShock teleoperator that emits SO-100 / SO-101 joint position actions."""

from __future__ import annotations

import logging
import time
from typing import Any

from lerobot.lerobot_types import RobotObservation
from lerobot.utils.decorators import check_if_already_connected, check_if_not_connected
from lerobot.utils.errors import DeviceNotConnectedError
from lerobot.utils.import_utils import require_package

from ..teleoperator import Teleoperator
from .configuration_so100_ps4 import SO100PS4TeleopConfig
from .control import (
    BUTTON_L1,
    BUTTON_R1,
    BUTTON_SQUARE,
    MOTOR_NAMES,
    SPEED_MAX,
    SPEED_MIN,
    SPEED_STEP,
    apply_cartesian_mode,
    apply_joint_mode,
    default_bounds,
    print_controls,
    read_pad,
)
from .kinematics import ArmKinematics

logger = logging.getLogger(__name__)


class SO100PS4Teleop(Teleoperator):
    """Integrate DualShock sticks into absolute SO-100 joint goals."""

    config_class = SO100PS4TeleopConfig
    name = "so100_ps4"

    def __init__(self, config: SO100PS4TeleopConfig):
        require_package("pygame", extra="gamepad")
        super().__init__(config)
        self.config = config
        if config.mode not in ("cartesian", "joint"):
            raise ValueError(f"Unsupported mode {config.mode!r}; use 'cartesian' or 'joint'.")
        if config.speed <= 0:
            raise ValueError("--teleop.speed must be greater than 0.")

        self._pad = None
        self._kinematics: ArmKinematics | None = None
        self._command: dict[str, float] | None = None
        self._bounds = default_bounds(use_degrees=config.use_degrees)
        self._speed = float(config.speed)
        self._mode = config.mode
        self._last_t: float | None = None
        self._l1_was_down = False
        self._r1_was_down = False
        self._square_was_down = False
        self._connected = False

    @property
    def action_features(self) -> dict[str, type]:
        return {f"{name}.pos": float for name in MOTOR_NAMES}

    @property
    def feedback_features(self) -> dict[str, type]:
        return {}

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def is_calibrated(self) -> bool:
        return True

    def calibrate(self) -> None:
        return

    def configure(self) -> None:
        return

    @check_if_already_connected
    def connect(self, calibrate: bool = True) -> None:
        del calibrate  # no hardware calibration for a gamepad
        import pygame
        import pygame._sdl2.controller as gamepad

        pygame.init()
        gamepad.init()
        if gamepad.get_count() == 0:
            raise DeviceNotConnectedError(
                "No controller found. Plug the PS4 controller in over USB and close Steam if it has captured it."
            )

        self._pad = gamepad.Controller(0)
        logger.info("%s connected: %s", self, self._pad.name)

        if self._mode == "cartesian":
            self._ensure_kinematics()

        print_controls(self._mode, self._speed)
        self._connected = True

    def _ensure_kinematics(self) -> ArmKinematics:
        if self._kinematics is not None:
            return self._kinematics
        urdf_path = self.config.resolved_urdf_path()
        if not urdf_path.is_file():
            raise FileNotFoundError(
                f"Arm model not found at {urdf_path}. Pass --teleop.urdf_path=... "
                "or start with --teleop.mode=joint."
            )
        self._kinematics = ArmKinematics(urdf_path)
        return self._kinematics

    def sync_from_observation(self, observation: RobotObservation) -> None:
        """Seed the internal joint command from the follower observation once.

        Called by ``lerobot-record`` / ``lerobot-teleoperate`` before ``get_action``.

        IMPORTANT — do not reintroduce idle goal←present resync:
        After the first seed, keep ``_command`` as the absolute goal while the sticks
        are idle so the motors hold against gravity. Continuously overwriting
        ``_command`` with ``Present_Position`` when inputs are idle makes any gravity
        sag the new target; the arm then slowly collapses even though torque is on.
        That regression was observed on the SO-100 follower with PS4 teleop.
        """
        # Seed once only. See docstring: never snap idle goals to present position.
        if self._command is not None:
            return

        measured = {}
        for name in MOTOR_NAMES:
            key = f"{name}.pos"
            if key not in observation:
                return
            measured[key] = float(observation[key])

        self._command = measured
        self._last_t = time.perf_counter()

    @check_if_not_connected
    def get_action(self) -> dict[str, float]:
        import pygame

        if self._command is None:
            raise RuntimeError(
                f"{self} has no joint seed yet. The record/teleoperate loop must call "
                "sync_from_observation(robot.get_observation()) before get_action()."
            )

        pygame.event.pump()
        assert self._pad is not None

        now = time.perf_counter()
        if self.config.dt is not None:
            dt = float(self.config.dt)
        elif self._last_t is None:
            dt = 1.0 / 30.0
        else:
            dt = max(1e-3, min(0.1, now - self._last_t))
        self._last_t = now

        l1_down = bool(self._pad.get_button(BUTTON_L1))
        r1_down = bool(self._pad.get_button(BUTTON_R1))
        square_down = bool(self._pad.get_button(BUTTON_SQUARE))
        if l1_down and not self._l1_was_down:
            self._speed = max(SPEED_MIN, round(self._speed - SPEED_STEP, 2))
            logger.info("Speed scale: %s", self._speed)
        if r1_down and not self._r1_was_down:
            self._speed = min(SPEED_MAX, round(self._speed + SPEED_STEP, 2))
            logger.info("Speed scale: %s", self._speed)
        if square_down and not self._square_was_down:
            if self._mode == "cartesian":
                self._mode = "joint"
                print_controls(self._mode, self._speed)
            else:
                try:
                    self._ensure_kinematics()
                except FileNotFoundError as exc:
                    logger.warning("%s", exc)
                else:
                    self._mode = "cartesian"
                    print_controls(self._mode, self._speed)
        self._l1_was_down = l1_down
        self._r1_was_down = r1_down
        self._square_was_down = square_down

        rates = read_pad(self._pad)
        if self._mode == "cartesian":
            apply_cartesian_mode(
                self._command,
                self._ensure_kinematics(),
                rates,
                self._bounds,
                self._speed,
                dt,
            )
        else:
            apply_joint_mode(
                self._command,
                {
                    "shoulder_pan": rates["left_x"],
                    "shoulder_lift": rates["left_y"],
                    "elbow_flex": rates["right_y"],
                    "wrist_flex": rates["dpad_y"],
                    "wrist_roll": rates["right_x"],
                    "gripper": rates["gripper"],
                },
                self._bounds,
                self._speed,
                dt,
            )

        return dict(self._command)

    def send_feedback(self, feedback: dict[str, Any]) -> None:
        # Gamepad has no haptic path; observation sync uses sync_from_observation.
        del feedback

    @check_if_not_connected
    def disconnect(self) -> None:
        import pygame

        if self._pad is not None:
            self._pad = None
        self._connected = False
        self._command = None
        self._last_t = None
        pygame.quit()
        logger.info("%s disconnected.", self)
