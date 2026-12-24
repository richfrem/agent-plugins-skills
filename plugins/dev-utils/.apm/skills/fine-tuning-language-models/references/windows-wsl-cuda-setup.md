# Local CUDA environment (WSL2 or Linux)

## 1. Check the GPU

1. On Windows 11, install WSL2 with Ubuntu 22.04 or later.
2. Install the NVIDIA driver **on Windows only**. Never install a Linux display driver inside WSL2.
3. In the WSL2 terminal, `nvidia-smi` must list the GPU and a CUDA version.

## 2. Create the environment

A plain `pip install torch` can pull a CPU-only build, so install PyTorch first from the CUDA index that matches your driver ([PyTorch selector](https://pytorch.org/get-started/locally/)):

```bash
python3 -m venv ~/ml_env
source ~/ml_env/bin/activate
pip install --upgrade pip
pip install torch --index-url https://download.pytorch.org/whl/<cuda-tag>
python -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0))"
pip install unsloth pyyaml
```

Run the PyTorch check again after installing `unsloth`: a dependency can replace the CUDA build. Let `unsloth` choose its own `bitsandbytes` and `triton` versions, and record the working set with `pip freeze`.

## 3. Confirm

```bash
python3 scripts/verify_ml_environment.py
```

`ready_for_training` must be `true`. Merging and GGUF export run in the same environment.
