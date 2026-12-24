# Choosing a base model

Model families change quickly. Check each candidate on the Hub before every new project.

## Checklist

1. **Fits where it will run.** At Q4_K_M a model needs roughly 0.6 GB per billion parameters, plus context. About 8B is comfortable on a 16 GB laptop, 14B is tight, and 30B or more needs a GPU host.
2. **Fits the training GPU** with 4-bit QLoRA: about 8B on 16 GB (T4), 14B on 24 GB (L4), 32B on 40 GB (A100). A larger GPU buys context length, batch size or 16-bit LoRA.
3. **Supported by Unsloth**, so `train.py` can merge it and export GGUF.
4. **A licence that allows your use**, including publishing derived weights if you plan to.
5. **Safetensors only**, with no `trust_remote_code`.
6. **Known chat template.** `generate_modelfile.py` writes ChatML by default. Other families need `--template-file` and `--stop`.
7. **LoRA target modules.** The names in the config suit Llama-style and Qwen-style models. Check them for other architectures.

## Starting points

| Model size | Train on | Notes |
|---|---|---|
| 7-8B (for example Qwen3 8B, Llama 3.1 8B) | T4 or L4 | Good first choice; licences and templates differ |
| 12-14B | L4 or A100 | Better reasoning, tight on a 16 GB laptop |
| 32B dense or mixture-of-experts | A100 | Needs GPU inference |

Fine-tuning suits style, format and behaviour. For facts that change, use retrieval and train the model to answer from supplied evidence.
