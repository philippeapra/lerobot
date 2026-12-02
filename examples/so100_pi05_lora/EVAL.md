# Eval checklist — SO-100 cube→bowl LoRA

Eval = **run a saved checkpoint on the real arm** and score success. Training loss is not eval.

Upstream detail: [`jinnymo/so101-pi05-base` docs/06](https://github.com/jinnymo/so101-pi05-base/blob/main/docs/06-inference.md) (hardware loop) and [docs/07 §7–8](https://github.com/jinnymo/so101-pi05-base/blob/main/docs/07-lora-finetuning.md) (adapter load + checkpoint sweep).

This stack’s verified inference host was **Ubuntu + CUDA**, not the Windows record laptop. Plan on a Linux box with a GPU next to the arm (or dual-boot), using the VLASH env from [`README.md`](./README.md) / `scripts/setup_vlash.sh` (inference needs the same patches, especially `run.py`).

---

## 0. What you need on disk

| Piece | Where |
|---|---|
| Base | `dongyoonkim/so101-pi05-base` (local dir after `hf download`) |
| Adapter ckpt | Hub [`philippeapra/pi05_so100_cube_bowl_lora`](https://huggingface.co/philippeapra/pi05_so100_cube_bowl_lora) → e.g. `checkpoints/010000/pretrained_model/` |
| Patched VLASH | commit `22cbabf…` + the four files from the base repo (same as train) |

**`policy.path` must be the `pretrained_model` directory**, not the step folder above it.

```bash
CKPT=.../checkpoints/010000/pretrained_model
ls -d "$CKPT/lora_adapters" && basename "$CKPT"   # must print .../lora_adapters and pretrained_model
# Also required next to lora_adapters:
ls "$CKPT/normalize_buffers.pt" "$CKPT/config.json" "$CKPT/train_config.json"
```

Missing `normalize_buffers.pt` → actions become **`nan`** at inference (silent failure mode).

**Hardcode the merge base** in patched `vlash/run.py` (adapter branch) to your local so101 base, not `lerobot/pi05_base`:

```python
base_model_path = "/path/to/so101-pi05-base"
```

Wrong base does not crash; the arm just behaves like an untuned prior.

---

## 1. Match training cameras and language

Your demos / converted dataset:

| Physical | Policy slot |
|---|---|
| overhead / front | `base_0_rgb` |
| wrist | `left_wrist_0_rgb` |
| (none) | filled by `empty_cameras: 1` → dummy `right_wrist_0_rgb` |

Robot YAML camera **keys must be those slot names** (not `front` / `wrist`).

```yaml
robot:
  cameras:
    base_0_rgb: { type: opencv, index_or_path: <overhead>, width: 640, height: 480, fps: 20, fourcc: MJPG }
    left_wrist_0_rgb: { type: opencv, index_or_path: <wrist>, width: 640, height: 480, fps: 20, fourcc: MJPG }

policy:
  empty_cameras: 1
```

**`single_task`** must be the same string used when recording:

`pick the cube and put it in the bowl`

**`fps: 20`** — match the dataset (do not use the upstream eval’s 30 unless you re-recorded at 30).

Confirm which USB index is which by grabbing a still from each node before trusting motion.

---

## 2. Dry run first (motors not commanded)

Uses cameras + policy + action decode; prints actions; does **not** `send_action` when `VLASH_DRY_RUN=1`.

```bash
export VLASH_DRY_RUN=1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export VLASH_SAFE_DEG=180

# Linux USB cams: prefer their v4l2_launch.py wrapper if OpenCV backend flakes
python inference/v4l2_launch.py run inference/eval.yaml \
  --policy.path="$CKPT" \
  --policy.compile_model=false \
  --inference_overlap_steps=0 \
  --policy.empty_cameras=1 \
  --fps=20 \
  --single_task="pick the cube and put it in the bowl" \
  --control_time_s=30
```

**Pass only if you see:**

1. `[LoRA] Loaded adapter weights from ...`
2. `[patch] normalize_buffers.pt applied ...` (or equivalent)
3. `[step 0] action: {'shoulder_pan.pos': ..., ...}` — **six finite `.pos` values**, no `nan`

If cameras are swapped, nothing errors — motion will just be wrong later. Fix indexing now.

---

## 3. Live eval protocol

1. E-stop / hand near power; clear workspace.
2. Same lighting and camera mounts as recording as much as possible.
3. Reset: cube + bowl in a **demo-like** pose (start constrained; then vary).
4. `VLASH_DRY_RUN=0`, enable compile/overlap only after dry run is clean.
5. Run a fixed wall time (e.g. 45–90 s) or until success/fail is obvious.
6. Score the episode; reset; repeat.

Suggested first live knobs (from upstream, with **fps 20**):

```bash
export VLASH_DRY_RUN=0
export VLASH_SAFE_DEG=180

python inference/v4l2_launch.py run inference/eval.yaml \
  --policy.path="$CKPT" \
  --policy.compile_model=true \
  --inference_overlap_steps=8 \
  --policy.n_action_steps=20 \
  --policy.num_inference_steps=15 \
  --policy.empty_cameras=1 \
  --fps=20 \
  --single_task="pick the cube and put it in the bowl" \
  --control_time_s=90
```

Abort if joints command absurd magnitudes (`VLASH_SAFE_DEG`).

---

## 4. How to score

Keep a simple sheet (10–20 trials per checkpoint):

| Trial | Reset OK? | Grasp? | In bowl? | Notes |
|---|---|---|---|---|
| 1 | | | | |

- **Success** = cube ends in bowl (your call on “mostly in” vs strict).
- Report **success rate** (e.g. 7/10).
- Log failure mode: miss, drop, push bowl, freeze, oscillate, wrong direction.

Do **not** change task text mid-sweep when comparing checkpoints.

---

## 5. Which checkpoint to keep

Lowest train loss ≠ best on hardware (upstream saw best policy earlier than best loss).

For a 20k schedule with saves every 2k:

1. Upload/evaluate **8k, 10k, 12k** first (you’re already near this band).
2. Hold constant: cameras, fps, task string, overlap/compile settings.
3. Only change `--policy.path`.
4. Keep the step with the best success rate (and safest motion).

Artifacts already on Hub:

- Checkpoints: `philippeapra/pi05_so100_cube_bowl_lora`
- Dataset (reference): `philippeapra/so100_cube_bowl_v2_pi05_slots`

---

## 6. Common failures

| Symptom | Likely cause |
|---|---|
| All `nan` actions | Missing / unloaded `normalize_buffers.pt` |
| Moves like random base, no error | Wrong `policy.path` depth or adapter not found; or merge base still `lerobot/pi05_base` |
| Startup: camera name mismatch | Robot keys not `base_0_rgb` / `left_wrist_0_rgb`; or `empty_cameras` not 1 |
| Looks “drunk” but loads fine | Cameras swapped; fps mismatch (20 vs 30); different task phrasing |
| Oscillation at chunk boundaries | Enable overlap + compile + their blend patch (3.3) |

---

## 7. Minimal order of operations

1. Finish/upload **10k** (and keep 8k).
2. Terminate GPU pod once Hub has the step dirs you care about.
3. On Linux robot PC: VLASH env + patches + base + download ckpts.
4. Dry run → fix nans/paths/cameras.
5. 10 live trials @ 8k and 10k → pick winner.
6. Only then consider more training or 12k–20k resume.
