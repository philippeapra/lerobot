# SO-100 recording guide (PS4 + Rerun)

Read this **before** running `lerobot-record`. Nothing uploads to Hugging Face until you **quit the whole session**.

---

## What the loop does (why it feels like it “restarts”)

Recording is a **repeating cycle**. That is normal — not a crash.

```
  ┌─────────────────────────────┐
  │  RECORD episode N           │  ← demos are saved only when this phase ends cleanly
  │  (~30 s, or until you press →)│
  └──────────────┬──────────────┘
                 ▼
  ┌─────────────────────────────┐
  │  RESET (~10 s)              │  ← put cube/bowl back; still drive with PS4
  │  (not saved to the dataset) │
  └──────────────┬──────────────┘
                 ▼
           episode N+1 … until 50 episodes or you press q
```

| Log line | Meaning |
| --- | --- |
| `Recording episode 0` | First demo. **0-based** index (episode 2 = your 3rd kept demo if none were discarded). |
| `Reset the environment` | Pause to rearrange the scene. **Not** a new recording yet. |
| `Re-record episode` | You pressed ← — last demo discarded, same index again. |
| `Stop recording` / `Exiting` | Session over. **Then** it may push to the Hub. |

**Common confusion:** pressing **→** (or `n`) during **RESET** ends the reset early and jumps straight into the next episode. If you mash →, it will look like it “keeps restarting.” During reset, **don’t press →** unless you are ready for the next demo.

---

## Before you start (checklist)

1. Arm powered, COM port free (no other teleop/record process).
2. PS4 on USB; **Steam closed**.
3. Lens caps off; wrist = OpenCV **1**, overhead = **2** (re-check if you replugged USB).
4. Practice once: `python examples/so100_ps4_teleop.py --port COM5 --id my_so100_follower`
5. Scene ready: cube + bowl in view of **both** cameras.
6. Activate venv: `.\.venv\Scripts\Activate.ps1`

---

## Controls

### Keyboard (episode flow — keep the PowerShell window focused)

| Key | When | Effect |
| --- | --- | --- |
| `→` or `n` | During **RECORD** | End this demo and **keep** it, then go to RESET |
| `→` or `n` | During **RESET** | Skip remaining reset time → start next episode **immediately** |
| `←` or `r` | During **RECORD** | **Discard** this demo and redo the same episode index |
| `ESC` or `q` | Anytime | End the **whole session** (then upload if enabled) |

### PS4 (moving the arm)

| Input | Cartesian (default) |
| --- | --- |
| Left stick | Slide gripper on the table |
| Right stick up/down | Raise / lower |
| Right stick left/right | Twist |
| L2 / R2 | Close / open gripper |
| L1 / R1 | Slower / faster |
| Square | Switch Cartesian ↔ joint |

Triangle does **not** quit `lerobot-record` — use `q` / ESC.

---

## Rerun (live cameras + joints)

`--display_data=true` opens the **Rerun** viewer so you can watch wrist/overhead images and joint values while recording.

### How to use it

1. Start `lerobot-record` with `--display_data=true` (command below).
2. A **Rerun** window should appear (or focus it from the taskbar).
3. In the left sidebar, open streams such as:
   - `observation.images.wrist`
   - `observation.images.front` (overhead)
   - joint / action time series
4. Timeline at the bottom: scrub only matters when replaying saved data; **live** recording keeps updating the latest frame.
5. Keep Rerun open; do **not** close it mid-session or you lose the live view (recording can continue).

### If Rerun makes the arm laggy again

We already use light settings (`h264`, 20 fps). If control still stutters:

- Close other heavy apps.
- Or set `--display_data=false` and use practice teleop’s pygame preview separately to frame cameras, then record without Rerun.
- Or try `--display_compressed_images=true` (less bandwidth to the viewer).

### Optional: Foxglove instead of Rerun

`--display_mode=foxglove` then connect the Foxglove app to `ws://127.0.0.1:8765`.

---

## Recommended record command (with Rerun)

```powershell
cd C:\Users\PHILIPPE\IdeaProjects\so-100-setup
.\.venv\Scripts\Activate.ps1

$HF_USER = (hf auth whoami --format quiet 2>$null).Trim()
if (-not $HF_USER) { $HF_USER = "philippeapra" }

lerobot-record `
  --robot.type=so100_follower `
  --robot.port=COM5 `
  --robot.id=my_so100_follower `
  --robot.cameras="{ wrist: {type: opencv, index_or_path: 1, width: 640, height: 480, fps: 20, fourcc: MJPG}, front: {type: opencv, index_or_path: 2, width: 640, height: 480, fps: 20, fourcc: MJPG}}" `
  --teleop.type=so100_ps4 `
  --teleop.mode=cartesian `
  --teleop.speed=1.0 `
  --dataset.repo_id=$HF_USER/so100_cube_bowl `
  --dataset.single_task="pick the cube and put it in the bowl" `
  --dataset.num_episodes=50 `
  --dataset.episode_time_s=45 `
  --dataset.reset_time_s=15 `
  --dataset.fps=20 `
  --dataset.streaming_encoding=true `
  --dataset.encoder_threads=4 `
  --dataset.encoder_queue_maxsize=60 `
  --dataset.rgb_encoder.vcodec=h264 `
  --display_data=true
```

Notes for this recipe:

- **`episode_time_s=45`**: more time per demo before auto-stop (you can still end early with →).
- **`reset_time_s=15`**: more time to reset the scene — **hands off → during this**.
- **`fps=20` + `h264`**: keeps control responsive on this laptop.
- Hub push happens **only after** you quit (`q`). Until then data stays local under `~/.cache/huggingface/lerobot/philippeapra/so100_cube_bowl_YYYYMMDD_HHMMSS`.

---

## One clean demo (first time)

1. Start the command above; wait until you see `Recording episode 0` and Rerun shows both cameras.
2. With PS4, do **one** pick cube → place in bowl.
3. Press **→** once to keep it.
4. During `Reset the environment`, put the cube back. **Do not press →.**
5. When `Recording episode 1` appears, do the next demo.
6. After a few good demos, press **`q`** to stop and (optionally) upload.

If a demo was bad: press **←** during that recording (before →) to discard and retry the same episode number.

---

## Next: π₀.₅ LoRA finetune

After the dataset is on the Hub, use the pinned VLASH recipe (not stock `lerobot-train` with `dongyoonkim/so101-pi05-base`):

→ [`so100_pi05_lora/README.md`](./so100_pi05_lora/README.md)

Converted training copy (v2.1 + `base_0_rgb` / `left_wrist_0_rgb`, private):  
[`philippeapra/so100_cube_bowl_v2_pi05_slots`](https://huggingface.co/datasets/philippeapra/so100_cube_bowl_v2_pi05_slots)
