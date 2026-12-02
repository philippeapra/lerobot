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

from dataclasses import dataclass
from pathlib import Path

from ..config import TeleoperatorConfig

# Repo root is five levels above this file: .../src/lerobot/teleoperators/so100_ps4/
_REPO_ROOT = Path(__file__).resolve().parents[4]
_DEFAULT_URDF = _REPO_ROOT / "examples" / "phone_to_so100" / "SO101" / "so101_new_calib.urdf"


@TeleoperatorConfig.register_subclass("so100_ps4")
@dataclass
class SO100PS4TeleopConfig(TeleoperatorConfig):
    """Drive an SO-100 / SO-101 follower with a DualShock / PS4-style gamepad.

    Outputs absolute `{joint}.pos` actions matching the follower action space, so it
    plugs into ``lerobot-record`` / ``lerobot-teleoperate`` without extra processors.
    """

    # cartesian: move the gripper in space (needs URDF). joint: jog each joint.
    mode: str = "cartesian"
    # Starting speed scale; L1 / R1 change it live.
    speed: float = 1.0
    # Path to so101_new_calib.urdf. Required for cartesian mode.
    urdf_path: str | None = None
    # Must match the follower ``use_degrees`` setting (SO-100 defaults to True).
    use_degrees: bool = True
    # Fixed dt override in seconds. None = measure wall time between get_action calls.
    dt: float | None = None

    def resolved_urdf_path(self) -> Path:
        if self.urdf_path:
            return Path(self.urdf_path)
        return _DEFAULT_URDF
