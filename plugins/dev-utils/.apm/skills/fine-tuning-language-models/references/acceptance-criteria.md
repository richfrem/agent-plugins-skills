# Acceptance criteria

## Without a GPU

1. `chat_dataset.py` exits 0 for the training file, held-out file and manifest.
2. `train.py --dry-run` exits 0 for every profile the project uses, with no `blockers`.
3. `build_eval_payloads.py` writes one payload per held-out prompt.
4. `generate_modelfile.py` uses the template and stop values of the chosen base model.

## With a GPU, after approval

5. The smoke run saves `adapter/` and `run-manifest.json`.
6. The full run finishes; `--stage all` also writes `merged/` and a GGUF file.
7. Base and tuned answers are saved for every held-out prompt and compared against criteria set beforehand.
8. The GGUF model loads and answers in the target runtime.

## Before calling it finished

9. No Colab session is left running.
10. Uploads happened only with approval, to the intended repository and visibility.
11. The report separates checks that ran from checks that were skipped.
