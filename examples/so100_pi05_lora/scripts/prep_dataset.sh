#!/usr/bin/env bash
# Download a LeRobot v3 dataset, convert to v2.1, rename cameras onto pi0.5 slots.
set -euo pipefail

ROOT="${ROOT:-/workspace}"
# Hub dataset used for the cube→bowl SO-100 demos (override as needed)
DATASET_REPO_ID="${DATASET_REPO_ID:-philippeapra/so100_cube_bowl_20261126_232602}"
V3_DIR="${V3_DIR:-${ROOT}/datasets/so100_cube_bowl_v3}"
V2_DIR="${V2_DIR:-${ROOT}/datasets/so100_cube_bowl_v2}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=/dev/null
source "${ROOT}/miniconda/etc/profile.d/conda.sh"
conda activate so101-lora
export HF_HOME="${HF_HOME:-${ROOT}/hf}"

echo "==> Download ${DATASET_REPO_ID}"
mkdir -p "${ROOT}/datasets"
hf download "${DATASET_REPO_ID}" --repo-type dataset --local-dir "${V3_DIR}"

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
