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

"""Shared DualShock stick → SO-100 joint command helpers."""

from __future__ import annotations

import numpy as np

from .kinematics import ARM_JOINTS, ArmKinematics, rot_z

DEADZONE = 0.15
# SDL game-controller axes. These stay on the same physical control when Windows
# presents a DualShock as an Xbox pad, which raw axis numbers do not.
AXIS_LEFT_X = 0
AXIS_LEFT_Y = 1
AXIS_RIGHT_X = 2
AXIS_RIGHT_Y = 3
AXIS_L2 = 4
AXIS_R2 = 5
BUTTON_SQUARE = 2
BUTTON_TRIANGLE = 3
BUTTON_L1 = 9
BUTTON_R1 = 10
BUTTON_DPAD_UP = 11
BUTTON_DPAD_DOWN = 12
SPEED_STEP = 0.25
SPEED_MIN = 0.25
SPEED_MAX = 3.0
# Full-stick gripper speed in Cartesian mode, metres per second, and yaw in degrees per second.
EE_SPEED_M_S = 0.06
YAW_SPEED_DEG_S = 60.0
# Full-stick speeds at speed scale 1. Body joints are degrees per second. Gripper is percent per second.
SPEEDS = {
    "shoulder_pan": 35.0,
    "shoulder_lift": 35.0,
    "elbow_flex": 35.0,
    "wrist_flex": 35.0,
    "wrist_roll": 60.0,
    "gripper": 40.0,
}
MOTOR_NAMES = (*ARM_JOINTS, "gripper")


def stick(pad, axis: int) -> float:
    value = pad.get_axis(axis) / 32767.0
    if abs(value) < DEADZONE:
        return 0.0
    return max(-1.0, min(1.0, value))


def trigger(pad, axis: int) -> float:
    value = pad.get_axis(axis) / 32767.0
    if value < DEADZONE:
        return 0.0
    return max(0.0, min(1.0, value))


def read_pad(pad) -> dict[str, float]:
    return {
        "left_x": stick(pad, AXIS_LEFT_X),
        "left_y": -stick(pad, AXIS_LEFT_Y),
        "right_x": stick(pad, AXIS_RIGHT_X),
        "right_y": -stick(pad, AXIS_RIGHT_Y),
        "dpad_y": float(pad.get_button(BUTTON_DPAD_UP)) - float(pad.get_button(BUTTON_DPAD_DOWN)),
        "gripper": trigger(pad, AXIS_R2) - trigger(pad, AXIS_L2),
    }


def inputs_idle(rates: dict[str, float]) -> bool:
    return all(abs(value) < 1e-6 for value in rates.values())


def default_bounds(use_degrees: bool = True) -> dict[str, tuple[float, float]]:
    """Soft joint limits when follower calibration is not available to the teleop."""
    body = (-180.0, 180.0) if use_degrees else (-100.0, 100.0)
    return {name: body for name in ARM_JOINTS} | {"gripper": (0.0, 100.0)}


def apply_joint_mode(
    command: dict[str, float],
    rates: dict[str, float],
    bounds: dict[str, tuple[float, float]],
    speed: float,
    dt: float,
) -> None:
    for name, rate in rates.items():
        key = f"{name}.pos"
        low, high = bounds[name]
        command[key] = min(high, max(low, command[key] + rate * SPEEDS[name] * speed * dt))


def apply_cartesian_mode(
    command: dict[str, float],
    kinematics: ArmKinematics,
    rates: dict[str, float],
    bounds: dict[str, tuple[float, float]],
    speed: float,
    dt: float,
) -> None:
    joints = np.array([command[f"{name}.pos"] for name in ARM_JOINTS], dtype=float)
    target = kinematics.forward(joints)
    target[:3, 3] = target[:3, 3] + np.array(
        [rates["left_y"], -rates["left_x"], rates["right_y"]], dtype=float
    ) * (EE_SPEED_M_S * speed * dt)
    target[:3, :3] = rot_z(rates["right_x"] * YAW_SPEED_DEG_S * speed * dt) @ target[:3, :3]
    solved = kinematics.solve(joints, target)
    for index, name in enumerate(ARM_JOINTS):
        low, high = bounds[name]
        command[f"{name}.pos"] = float(min(high, max(low, solved[index])))
    low, high = bounds["gripper"]
    command["gripper.pos"] = min(
        high, max(low, command["gripper.pos"] + rates["gripper"] * SPEEDS["gripper"] * speed * dt)
    )


def print_controls(mode: str, speed: float) -> None:
    print(f"Mode: {mode}    speed scale: {speed}")
    if mode == "cartesian":
        print("Left stick   slide the gripper across the table")
        print("Right stick  up/down raises it, left/right twists it")
    else:
        print("Left stick   pan / lift")
        print("Right stick  wrist roll / elbow")
        print("D-pad        wrist flex")
    print("L2 / R2      gripper close / open")
    print("L1 / R1      slower / faster")
    print("Square       switch between gripper and joint control")
