#!/usr/bin/env bash
# Launch (or resume) VLASH LoRA training.
# Usage:
#   bash run_train.sh /path/to/lora.yaml
#   RESUME=1 bash run_train.sh /path/to/lora.yaml
set -euo pipefail

ROOT="${ROOT:-/workspace}"
CONFIG="${1:-${ROOT}/lora.yaml}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_CONFIG="${SCRIPT_DIR}/../lora.yaml"

# shellcheck source=/dev/null
source "${ROOT}/miniconda/etc/profile.d/conda.sh"
conda activate so101-lora
export PATH="${ROOT}/miniconda/envs/so101-lora/bin:${PATH}"
export HF_HOME="${HF_HOME:-${ROOT}/hf}"
export HF_TOKEN="${HF_TOKEN:-}"
export HUGGING_FACE_HUB_TOKEN="${HUGGING_FACE_HUB_TOKEN:-${HF_TOKEN}}"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

# Re-apply patches in case pip reinstalled lerobot/vlash
SNAP="${ROOT}/base/so101-pi05-base"
PKG="$(python -c 'import lerobot, pathlib; print(pathlib.Path(lerobot.__file__).parent)')"
cp "${SNAP}/training-docker/patched/train.py" "${ROOT}/src/vlash/vlash/train.py"
cp "${SNAP}/training-docker/patched/run.py" "${ROOT}/src/vlash/vlash/run.py"
cp "${SNAP}/training-docker/patched/modeling_pi05.py" "${ROOT}/src/vlash/vlash/policies/pi05/modeling_pi05.py"
cp "${SNAP}/training-docker/patched/video_utils.py" "${PKG}/datasets/video_utils.py"

if [[ ! -f "${CONFIG}" && -f "${REPO_CONFIG}" ]]; then
  CONFIG="${REPO_CONFIG}"
fi
if [[ ! -f "${CONFIG}" ]]; then
  echo "Missing config: ${CONFIG}" >&2
  exit 1
fi

# Fresh run clears output_dir (LeRobot refuses an existing dir unless resume=true).
if [[ "${RESUME:-0}" != "1" ]]; then
  OUT_DIR="$(python - <<PY
import yaml
print(yaml.safe_load(open("${CONFIG}"))["output_dir"])
PY
)"
  rm -rf "${OUT_DIR}"
else
  echo "RESUME=1 → keeping output_dir; set resume: true in the yaml"
fi

echo "TRAIN_START $(date -Is) config=${CONFIG}"
vlash train "${CONFIG}"
echo "TRAIN_DONE $(date -Is)"
