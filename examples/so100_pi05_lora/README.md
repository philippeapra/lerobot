# SO-100 π₀.₅ LoRA on `dongyoonkim/so101-pi05-base`

Reproducible recipe for task LoRA finetuning of the community SO-101/SO-100
domain-adapted π₀.₅ base. This is **not** stock `lerobot-train` +
`lerobot/pi05_base`: the checkpoint was trained with **VLASH** and will not
load into current Hugging Face LeRobot (weight key layout differs).

Upstream references:

- Model: [`dongyoonkim/so101-pi05-base`](https://huggingface.co/dongyoonkim/so101-pi05-base)
- Docs / patches: [`jinnymo/so101-pi05-base`](https://github.com/jinnymo/so101-pi05-base) (`docs/07-lora-finetuning.md`)
- Stack: [VLASH](https://github.com/mit-han-lab/vlash) @ `22cbabfee0f57874987c75a35a7dac129e695db0`
- Dataset converter: [`jinnymo/lerobot-v3-v2-converter`](https://github.com/jinnymo/lerobot-v3-v2-converter)

Verified on RunPod **Secure A40** (48 GB) @ ~$0.59/hr with ~18 GB VRAM used at
batch 2 × accum 5. A 24 GB 4090 is likely enough at this batch; Community is
cheaper but preemptible.

---

## Pins (do not float)

| Component | Version |
|---|---|
| Python | 3.10 |
| ffmpeg | 7.1.1 (conda-forge) |
| VLASH | `22cbabfee0f57874987c75a35a7dac129e695db0` |
| torch | 2.7.1 (+cu126) |
| torchvision | 0.22.1 |
| torchcodec | **0.5** (not newer) |
| peft | **0.18.0** (not newer) |
| Base weights | `dongyoonkim/so101-pi05-base` |
| Patches | 4 files from that checkpoint’s `training-docker/patched/` |

After `pip install -e .` on VLASH, **force-reinstall** the torch/peft/torchcodec
pins — an unpinned upgrade breaks the verified stack.

---

## Why not stock LeRobot?

`dongyoonkim/so101-pi05-base` uses VLASH module names
(`model.action_expert…`, `state_cond`, etc.). Loading into current
`lerobot.policies.pi05` reports ~800 missing/unexpected tensors. Use this
recipe (or their Docker image), not `lerobot-train --policy.pretrained_path=…`.

---

## Layout on the GPU box

Default paths match a RunPod `/workspace` volume:

```text
/workspace/
  miniconda/envs/so101-lora/
  src/vlash/                          # checked out + patched
  src/lerobot-v3-v2-converter/
  base/so101-pi05-base/               # hf download + verify
  datasets/so100_cube_bowl_v3/        # Hub v3 dump
  datasets/so100_cube_bowl_v2/        # converted + renamed
  checkpoints/so100_cube_bowl_lora/   # local saves every 2000 steps
  hf/                                 # HF_HOME
  lora.yaml                           # copy from this folder
```

Copy this folder’s `lora.yaml` onto the machine (or mount the repo).

---

## One-shot setup

```bash
# On the GPU host (Linux + NVIDIA)
export ROOT=/workspace
export HF_TOKEN=…   # or HUGGING_FACE_HUB_TOKEN / RunPod secret

git clone <your-lerobot-fork> /workspace/src/lerobot-recipe   # or scp this examples/ tree
cd /workspace/src/lerobot-recipe/examples/so100_pi05_lora

bash scripts/setup_vlash.sh
bash scripts/prep_dataset.sh
# optional: edit DATASET_REPO_ID / paths in prep_dataset.sh or env vars

cp lora.yaml /workspace/lora.yaml
# edit pretrained_path / dataset.root / output_dir if not using /workspace defaults

bash scripts/run_train.sh /workspace/lora.yaml
# logs: follow with  tail -f /workspace/train.log  if you redirect there
```

### Dataset (use the converted Hub copy)

**Preferred for new pods / resume** — already v2.1 + pi05 camera slots (no convert/rename):

- [`philippeapra/so100_cube_bowl_v2_pi05_slots`](https://huggingface.co/datasets/philippeapra/so100_cube_bowl_v2_pi05_slots) (**private**)
- Download:
  ```bash
  hf download philippeapra/so100_cube_bowl_v2_pi05_slots \
    --repo-type dataset \
    --local-dir /workspace/datasets/so100_cube_bowl_v2
  ```
- Point `lora.yaml` `dataset.root` at that directory (`repo_id` can stay `so100_cube_bowl`).

**Source / rebuild from scratch** (only if you need to re-convert):

- Hub v3: `philippeapra/so100_cube_bowl_20261126_232602` (70 eps, fps 20)
- Then `bash scripts/prep_dataset.sh` (`front` → `base_0_rgb`, `wrist` → `left_wrist_0_rgb`)
- `policy.empty_cameras: 1` (3 slots − 2 real cams)

---

## Training config summary (`lora.yaml`)

| Knob | Value |
|---|---|
| Steps | 20 000 (saves every 2 000) |
| Batch × accum | 2 × 5 → effective 10 |
| dtype | bfloat16 |
| LoRA | peft r=16 α=16 |
| Hub push during train | **off** — saves stay on disk until uploaded |
| Uploaded checkpoints | [`philippeapra/pi05_so100_cube_bowl_lora`](https://huggingface.co/philippeapra/pi05_so100_cube_bowl_lora) (**private**; `checkpoints/002000`… as training progresses) |
| Expected wall clock (A40) | ~3.4–3.6 s/step → ~19–20 h for full 20k |
| Reference loss | their LoRA notes: ~0.10 → ~0.007 over 20k |

Loss often drops fast in the first few hundred steps; that is **not** full
convergence. Prefer evaluating mid-checkpoints (8k–12k) if cost-capped.

---

## Persist before terminating a pod

RunPod host-local “persistent” disks often die with **terminate**. Before
killing the machine:

1. Upload checkpoints to the existing private model repo
   [`philippeapra/pi05_so100_cube_bowl_lora`](https://huggingface.co/philippeapra/pi05_so100_cube_bowl_lora)
   (already seeded with 002000–008000 from the first A40 run; re-upload new step dirs as they appear):
   ```bash
   hf upload-large-folder philippeapra/pi05_so100_cube_bowl_lora \
     /workspace/checkpoints/so100_cube_bowl_lora \
     --repo-type model --private
   ```
2. Optionally upload the converted v2 dataset so you can skip convert next time
3. This git recipe rebuilds the env; it does **not** replace saved weights

You can `hf upload` a **finished** step directory while training continues; do
not touch a folder the trainer is still writing.

---

## Resume after a new pod

1. Re-run `scripts/setup_vlash.sh` (or restore from a network volume)
2. Restore dataset (`prep_dataset.sh` or download your saved v2)
3. Download base + your LoRA checkpoint tree into `output_dir`
4. In `lora.yaml` set `resume: true` (and keep the same `output_dir`)
5. `RESUME=1 bash scripts/run_train.sh /workspace/lora.yaml`

`RESUME=1` skips deleting `output_dir`. Fresh runs must clear it (LeRobot raises
if the directory already exists and `resume` is false).

---

## Eval on the real SO-100

After checkpoints are on the Hub, score them on the arm (success rate), don’t trust loss alone.

→ **[`EVAL.md`](./EVAL.md)** — dry run, camera keys, `normalize_buffers.pt`, adapter `policy.path`, live protocol, checkpoint sweep.

Inference assumes **Linux + CUDA + VLASH patches**; your recording laptop (Windows) is not the eval host from the upstream guide.

---

## Known footguns

1. **Stock LeRobot cannot load this base** — use VLASH + patches.
2. **torchcodec / peft drift** — pin 0.5 / 0.18.0 after VLASH install.
3. **v3 datasets** — VLASH path expects v2.1; always convert.
4. **Camera slot order** — training binds images by feature order; rename +
   reorder with `rename_slots.py`.
5. **Video timestamp tolerance** — after convert, some episodes can fail with
   `query timestamps … tolerance_s=0.0001` (e.g. parquet `0.00` vs video
   `0.05`). Drop or fix offending episodes, or raise tolerance in the patched
   video stack if you accept the sync skew.
6. **No auto Hub push** in this yaml — save off-box yourself.
7. **No RunPod spend cap** on the pod — prepaid balance is the only hard stop
   unless you add one.

---

## Files in this folder

| File | Role |
|---|---|
| `lora.yaml` | Exact VLASH train config from the A40 run |
| `scripts/setup_vlash.sh` | Miniconda env + VLASH pin + patches + pins |
| `scripts/prep_dataset.sh` | Hub download → v2.1 → camera rename |
| `scripts/rename_slots.py` | Camera key + feature-order fix |
| `scripts/run_train.sh` | Launch / resume helper |
