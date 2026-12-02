#!/usr/bin/env bash
# Prepare the cube→bowl dataset for VLASH / so101-pi05-base LoRA.
#
# Default: download the already-converted private Hub dataset (v2.1 + pi05 slots).
# Set REBUILD_FROM_V3=1 to re-download v3, convert, and rename instead.
set -euo pipefail

ROOT="${ROOT:-/workspace}"
# Preferred: pre-converted (skips v3→v2 + camera rename)
V2_HUB_REPO_ID="${V2_HUB_REPO_ID:-philippeapra/so100_cube_bowl_v2_pi05_slots}"
# Fallback source if REBUILD_FROM_V3=1
V3_HUB_REPO_ID="${V3_HUB_REPO_ID:-philippeapra/so100_cube_bowl_20261126_232602}"
V3_DIR="${V3_DIR:-${ROOT}/datasets/so100_cube_bowl_v3}"
V2_DIR="${V2_DIR:-${ROOT}/datasets/so100_cube_bowl_v2}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=/dev/null
source "${ROOT}/miniconda/etc/profile.d/conda.sh"
conda activate so101-lora
export HF_HOME="${HF_HOME:-${ROOT}/hf}"
mkdir -p "${ROOT}/datasets"

if [[ "${REBUILD_FROM_V3:-0}" != "1" ]]; then
  echo "==> Download converted v2.1 dataset ${V2_HUB_REPO_ID}"
  rm -rf "${V2_DIR}"
  hf download "${V2_HUB_REPO_ID}" --repo-type dataset --local-dir "${V2_DIR}"
  echo "DATASET_PREP_DONE → ${V2_DIR} (from Hub, no convert)"
  exit 0
fi

echo "==> REBUILD_FROM_V3=1 — download ${V3_HUB_REPO_ID}"
hf download "${V3_HUB_REPO_ID}" --repo-type dataset --local-dir "${V3_DIR}"

echo "==> Convert v3 → v2.1"
rm -rf "${V2_DIR}"
python "${ROOT}/src/lerobot-v3-v2-converter/v3_to_v2/convert.py" \
  --input "${V3_DIR}" \
  --output "${V2_DIR}"

echo "==> Rename camera slots (front→base, wrist→left_wrist)"
python "${SCRIPT_DIR}/rename_slots.py" \
  "${V2_DIR}" \
  front=base_0_rgb \
  wrist=left_wrist_0_rgb

echo "DATASET_PREP_DONE → ${V2_DIR}"
