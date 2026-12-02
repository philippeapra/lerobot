# SO-100 follower setup (Windows + PS4 + cameras)

This notes the working setup for a calibrated **SO-100 follower** on Windows, driven with a **PS4 DualShock**, with **wrist** and **overhead** OpenCV cameras.

Hardware used in this workspace:

| Piece | Detail |
| --- | --- |
| Arm | SO-100 follower, Feetech STS3215, MotorsBus on **COM5** |
| Calibration id | `my_so100_follower` (file under `~/.cache/huggingface/lerobot/calibration/robots/so_follower/`) |
| Controller | PS4 DualShock (USB; close Steam if it captures the pad) |
| Wrist camera | Innomaker U20CAM, OpenCV index **1** |
| Overhead camera | Innomaker U20CAM, OpenCV index **2** |
| Laptop webcam | OpenCV index **0** (unused) |

Do **not** leave lens caps on the Innomaker cams — they open as black frames.

## 1. Environment

From the repo root (LeRobot + Feetech extras already installed in `.venv`):

```powershell
cd C:\Users\PHILIPPE\IdeaProjects\so-100-setup
.\.venv\Scripts\Activate.ps1
uv sync --locked --extra core_scripts --extra feetech --extra gamepad
```

Optional: reset both robot cams to the **same** stock DirectShow defaults (stop teleop first):

```powershell
python examples/reset_cameras_default.py
```

Teleop does **not** change brightness / exposure.

## 2. One-time arm bring-up (already done)

Motor IDs (one motor at a time if the arm was assembled first — isolate each cable):

```powershell
lerobot-setup-motors --robot.type=so100_follower --robot.port=COM5
```

Expected IDs: shoulder_pan=1 … gripper=6, baud 1_000_000.

Calibrate (mid pose → Enter → sweep ranges → Enter):

```powershell
lerobot-calibrate --robot.type=so100_follower --robot.port=COM5 --robot.id=my_so100_follower
```

## 3. PS4 teleop (practice, no recording)

Scripts / modules:

| File | Role |
| --- | --- |
| `examples/so100_ps4_teleop.py` | Practice teleop + side-by-side camera preview |
| `src/lerobot/teleoperators/so100_ps4/` | `--teleop.type=so100_ps4` for `lerobot-record` / `lerobot-teleoperate` |
| `examples/reset_cameras_default.py` | Identical stock defaults for wrist + overhead |
| `examples/phone_to_so100/SO101/so101_new_calib.urdf` | Kinematic model for Cartesian mode (not in git: `*.urdf` is ignored) |

Get the URDF (required for `--mode cartesian`):

```powershell
git clone --depth 1 https://github.com/TheRobotStudio/SO-ARM100.git $env:TEMP\SO-ARM100
Copy-Item -Recurse $env:TEMP\SO-ARM100\Simulation\SO101 examples\phone_to_so100\SO101
```

Run practice teleop:

```powershell
python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower
```

Useful flags:

```powershell
python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower --mode joint
python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower --no-camera
python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower --wrist-camera 1 --overhead-camera 2
```

Preview uses **pygame** (this env has `opencv-python-headless`, so `cv2.imshow` is unavailable). Left pane = wrist, right pane = overhead.

Stock CLI teleop (no pygame preview; use Rerun with `--display_data=true` if you want video):

```powershell
lerobot-teleoperate `
  --robot.type=so100_follower --robot.port=COM5 --robot.id=my_so100_follower `
  --robot.cameras="{ wrist: {type: opencv, index_or_path: 1, width: 640, height: 480, fps: 30, fourcc: MJPG}, front: {type: opencv, index_or_path: 2, width: 640, height: 480, fps: 30, fourcc: MJPG}}" `
  --teleop.type=so100_ps4 --teleop.mode=cartesian --teleop.speed=1.0 `
  --display_data=true
```

### Controls

| Input | Cartesian mode (default) | Joint mode |
| --- | --- | --- |
| Left stick | Slide gripper over the table | shoulder pan / lift |
| Right stick up/down | Raise / lower gripper | elbow |
| Right stick left/right | Twist (yaw) | wrist roll |
| D-pad up/down | — | wrist flex |
| L2 / R2 | Gripper close / open | same |
| L1 / R1 | Slower / faster (steps of 0.25, range 0.25–3) | same |
| Square | Switch Cartesian ↔ joint | same |
| Triangle / Ctrl+C / close window | Quit practice teleop | same |

Cartesian mode needs the URDF next to the phone examples. Joint mode works without it.

## 4. Record a dataset (PS4 → Hub)

**Read [`SO100_RECORDING_GUIDE.md`](./SO100_RECORDING_GUIDE.md) first** — it explains the episode/reset loop, keyboard vs PS4, and Rerun.

Use the built-in recorder with `--teleop.type=so100_ps4`. Keyboard still owns episode control:

| Key | Action |
| --- | --- |
| `→` or `n` | End episode / keep it |
| `←` or `r` | Discard and re-record |
| `ESC` or `q` | Finish session |

```powershell
hf auth login
# Quiet whoami first; fall back to hardcoded name if the CLI is noisy/unavailable.
$HF_USER = (hf auth whoami --format quiet 2>$null).Trim()
if (-not $HF_USER) { $HF_USER = "philippeapra" }

lerobot-record `
  --robot.type=so100_follower `
  --robot.port=COM5 `
  --robot.id=my_so100_follower `
  --robot.cameras="{ wrist: {type: opencv, index_or_path: 1, width: 640, height: 480, fps: 30, fourcc: MJPG}, front: {type: opencv, index_or_path: 2, width: 640, height: 480, fps: 30, fourcc: MJPG}}" `
  --teleop.type=so100_ps4 `
  --teleop.mode=cartesian `
  --teleop.speed=1.0 `
  --dataset.repo_id=$HF_USER/so100_cube_bowl `
  --dataset.single_task="pick the cube and put it in the bowl" `
  --dataset.num_episodes=50 `
  --dataset.episode_time_s=30 `
  --dataset.reset_time_s=10 `
  --dataset.fps=20 `
  --dataset.streaming_encoding=true `
  --dataset.encoder_threads=4 `
  --dataset.encoder_queue_maxsize=60 `
  --dataset.rgb_encoder.vcodec=h264 `
  --display_data=true
```

On this Windows laptop, default `libsvtav1` starved the control loop. Prefer **`h264`** + **`fps=20`**. Match camera `fps` to `--dataset.fps`. Use **`--display_data=true`** for Rerun (live cams); if the arm gets laggy again, turn it off or see the recording guide. `h264_nvenc` failed here with the bundled FFmpeg.

Notes:

- Repo id is auto-stamped (`..._YYYYMMDD_HHMMSS`) unless you pass `--dataset.no_stamp=true`.
- Keep camera **keys** (`wrist`, `front`) identical for record / train / rollout.
- Practice 5–10 demos with `so100_ps4_teleop.py` before recording for real.
- During the reset window, drive the arm back with the PS4. Sticks idle **hold the last commanded pose** (they do **not** resync to measured joints — that would chase gravity sag).

## 5. Camera notes (Windows)

- Prefer `MJPG` at 640×480.
- Both cams need enough USB bandwidth — put them on **separate USB controllers** when possible (replugging both onto one hub often breaks the second open).
- Brief USB stalls: preview keeps the last good frame (does not abort teleop).
- If indices shuffle after replug, re-detect with a short OpenCV loop or pass `--wrist-camera` / `--overhead-camera`.
- Windows lists devices such as `Innomaker-U20CAM-720P` and `Innomaker-U20CAM-1080p-S1`.
- Overhead desk view is often brighter than the wrist cam. Practice teleop sets **manual DirectShow exposure** on the overhead (`front`) camera only (default `--overhead-exposure -7`). Wrist is unchanged. Tune with `-6` (brighter) or `-8` / `-9` (darker).

## 6. Sensible next steps

1. Practice pick-and-place with Cartesian teleop + both camera views.
2. Record ~50 episodes with `lerobot-record --teleop.type=so100_ps4`.
3. Visualize on https://huggingface.co/spaces/lerobot/visualize_dataset
4. Train (ACT smoke test, then π₀.₅) and run `lerobot-rollout` on the follower.

## 7. Troubleshooting

| Symptom | Fix |
| --- | --- |
| No motors on COM5 | Power (5 V 4 A for SO-100) + USB; Waveshare jumpers on **B** |
| No controller | USB DualShock; quit Steam; confirm pygame sees a joystick |
| Black camera frames | Remove lens caps; free the device (stop other apps) |
| Overhead preview too bright | Restart teleop; try `--overhead-exposure -8` or `-9` (wrist unchanged) |
| `Failed to open OpenCVCamera(N)` | Kill leftover `python`/`so100_ps4_teleop` processes; unplug/replug cams; use separate USB hubs; or `--no-camera` |
| `Access is denied` on COM5 | Same leftover process holding the serial port — kill it, then retry |
| `cv2.imshow` not implemented | Expected with headless OpenCV — use this pygame teleop |
| `latest frame is too old` | Preview path already softens this; unplug/replug cams if persistent |
| Cartesian fails / no URDF | Use `--mode joint` / `--teleop.mode=joint`, or restore `examples/phone_to_so100/SO101/so101_new_calib.urdf` |
| `has no joint seed yet` | Ensure you use stock `lerobot-record` / `lerobot-teleoperate` (they call `sync_from_observation`) |
| Arm droops when sticks are centered | Do **not** change `SO100PS4Teleop.sync_from_observation` to snap idle goals to present position — seed once, then hold `_command` (see docstring there) |
