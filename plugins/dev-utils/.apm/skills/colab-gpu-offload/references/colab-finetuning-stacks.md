# Fine-Tuning Stacks on Colab GPUs (Unsloth, Axolotl, TorchTune)

Guide for choosing the fastest fine-tuning stack and CUDA training settings on single-GPU Colab runtimes (`T4`, `L4`, `A100`, `G4`) vs. multi-GPU clusters. For a ready training script with data checks, use the `fine-tuning-language-models` skill.

## Contents

- [1. Stack Selection Matrix](#1-stack-selection-matrix)
- [2. The 4 CUDA Training Speed Levers](#2-the-4-cuda-training-speed-levers)
- [3. Minimal Unsloth + Packing Setup](#3-minimal-unsloth--packing-setup)

## 1. Stack Selection Matrix

| Stack | Best For | Colab GPU Behavior |
|---|---|---|
| **Unsloth** | Single-GPU SFT, DPO, GRPO (~2x faster, ~60–70% less VRAM via custom Triton kernels) | **T4 (`sm_75`)**: auto `float16` + xFormers/Triton (4-bit QLoRA up to 8B–9B). **L4/A100 (`sm_80`/`sm_89`)**: native `bfloat16` + FA2 (4-bit QLoRA 14B–32B on 40 GB, up to 70B on 80 GB). Built-in GGUF / safetensors export. |
| **Axolotl / LLaMA-Factory** | Multi-GPU clusters (4x–8x A100/H100) or DeepSpeed ZeRO-3 YAML pipelines | LLaMA-Factory can also delegate single-GPU runs to Unsloth. |
| **TorchTune** | Bleeding-edge architectures with zero external Triton patch dependencies | Native PyTorch `torch.compile` + FSDP2 (slower than Unsloth on 1 GPU). |

## 2. The 4 CUDA Training Speed Levers

1. **Sequence Packing (`packing=True`)**: Eliminates 40–70% padding waste on variable-length rows; often 2–3x throughput.
2. **QLoRA (4-bit NF4) vs. LoRA (16-bit)**: Use 4-bit QLoRA on T4/L4 (16–24 GB); on A100 (40–80 GB), 16-bit LoRA (`load_in_4bit=False`) is ~15–25% faster per step when weights fit.
3. **Target All Linear Projections**: `["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]` (`r=16` or `32`, `lora_dropout=0` for Unsloth's fast path).
4. **Fused Optimizer (`optim="adamw_8bit"` or `"paged_adamw_8bit"`)**: Cuts optimizer state VRAM by ~75%.

## 3. Minimal Unsloth + Packing Setup

```python
from unsloth import FastLanguageModel
from trl import SFTTrainer, SFTConfig

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="unsloth/Qwen2.5-Coder-7B-Instruct",
    max_seq_length=4096,
    dtype=None,         # Auto: float16 on T4, bfloat16 on L4/A100
    load_in_4bit=True,  # Set False on A100 40GB+ for faster 16-bit LoRA
)

model = FastLanguageModel.get_peft_model(
    model,
    r=16,
    lora_alpha=16,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    lora_dropout=0,     # Enables Unsloth fast patching
    bias="none",
    use_gradient_checkpointing="unsloth",
)

trainer = SFTTrainer(
    model=model,
    tokenizer=tokenizer,
    train_dataset=dataset,
    args=SFTConfig(
        dataset_text_field="text",
        max_seq_length=4096,
        packing=True,
        per_device_train_batch_size=4,
        gradient_accumulation_steps=4,
        learning_rate=2e-4,
        num_train_epochs=1,
        optim="adamw_8bit",
        bf16=True,      # Set bf16=False, fp16=True on T4
        logging_steps=10,
        output_dir="outputs",
    ),
)
trainer.train()

# Export straight to GGUF or merged safetensors (pair with managing-huggingface-assets)
model.save_pretrained_gguf("model_gguf", tokenizer, quantization_method="q4_k_m")
```
