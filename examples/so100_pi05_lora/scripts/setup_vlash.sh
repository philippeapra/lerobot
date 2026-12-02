#!/usr/bin/env bash
# Install the verified VLASH stack for so101-pi05-base LoRA finetunes.
# Target layout assumes RunPod-style /workspace; override ROOT if needed.
set -euo pipefail

ROOT="${ROOT:-/workspace}"
VLASH_COMMIT="22cbabfee0f57874987c75a35a7dac129e695db0"
BASE_REPO="dongyoonkim/so101-pi05-base"

export PATH="${ROOT}/miniconda/bin:${PATH:-}"
mkdir -p "${ROOT}/src" "${ROOT}/base" "${ROOT}/hf" "${ROOT}/checkpoints"

echo "==> Miniconda"
if [[ ! -x "${ROOT}/miniconda/bin/conda" ]]; then
  curl -fsSL https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -o /tmp/miniconda.sh
  bash /tmp/miniconda.sh -b -p "${ROOT}/miniconda"
fi
# shellcheck source=/dev/null
source "${ROOT}/miniconda/etc/profile.d/conda.sh"
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main || true
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r || true

echo "==> Env so101-lora (Python 3.10 + ffmpeg)"
conda create -y -n so101-lora python=3.10
conda activate so101-lora
conda install -y ffmpeg=7.1.1 -c conda-forge
pip install -U pip "huggingface_hub[cli]"

echo "==> Base checkpoint"
if [[ ! -f "${ROOT}/base/so101-pi05-base/model.safetensors" ]]; then
  hf download "${BASE_REPO}" --local-dir "${ROOT}/base/so101-pi05-base"
fi
python "${ROOT}/base/so101-pi05-base/scripts/verify_checkpoint.py" "${ROOT}/base/so101-pi05-base"

echo "==> VLASH @ ${VLASH_COMMIT}"
if [[ ! -d "${ROOT}/src/vlash/.git" ]]; then
  git clone https://github.com/mit-han-lab/vlash.git "${ROOT}/src/vlash"
fi
cd "${ROOT}/src/vlash"
git fetch --depth 1 origin "${VLASH_COMMIT}" || git fetch origin "${VLASH_COMMIT}"
git checkout "${VLASH_COMMIT}"
pip install -e .

# Pins from jinnymo/so101-pi05-base verified training env. Do NOT let pip float these.
pip install --force-reinstall \
  "torch==2.7.1" \
  "torchvision==0.22.1" \
  "torchcodec==0.5" \
  "peft==0.18.0"

echo "==> Apply so101-pi05-base patches"
SNAP="${ROOT}/base/so101-pi05-base"
PKG="$(python -c 'import lerobot, pathlib; print(pathlib.Path(lerobot.__file__).parent)')"
cp "${SNAP}/training-docker/patched/train.py" "${ROOT}/src/vlash/vlash/train.py"
cp "${SNAP}/training-docker/patched/run.py" "${ROOT}/src/vlash/vlash/run.py"
cp "${SNAP}/training-docker/patched/modeling_pi05.py" "${ROOT}/src/vlash/vlash/policies/pi05/modeling_pi05.py"
cp "${SNAP}/training-docker/patched/video_utils.py" "${PKG}/datasets/video_utils.py"

echo "==> Converter repo"
if [[ ! -d "${ROOT}/src/lerobot-v3-v2-converter/.git" ]]; then
  git clone --depth 1 https://github.com/jinnymo/lerobot-v3-v2-converter.git \
    "${ROOT}/src/lerobot-v3-v2-converter"
fi

python - <<'PY'
import peft
import torch
import torchcodec

print("torch", torch.__version__, "cuda", torch.cuda.is_available())
if torch.cuda.is_available():
    print("gpu", torch.cuda.get_device_name(0))
print("peft", peft.__version__)
print("torchcodec", torchcodec.__version__)
assert peft.__version__.startswith("0.18."), peft.__version__
assert torchcodec.__version__.startswith("0.5"), torchcodec.__version__
PY

echo "VLASH_ENV_DONE"
