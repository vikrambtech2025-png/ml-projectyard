# Fine-Tuned Model Collections

Supervised fine-tuning experiments for small language models — starting with **Qwen3-4B-Instruct** trained with **Unsloth** using 4-bit QLoRA (NF4 K-M quantization). Runs on a free Google Colab **T4 GPU**.

## Notebook

`qwen3-4b-K_M model (FineTunning_llm).ipynb` — end-to-end fine-tuning pipeline:

1. Install `unsloth`, `transformers`, `trl`, `bitsandbytes` (+ Colab GPU setup / Hugging Face login)
2. Load the base model (`unsloth/Qwen3-4B-Instruct-2507`) in 4-bit Unsloth format
3. Apply QLoRA (4-bit NF4, K-M) adapters
4. Supervised fine-tuning with `SFTTrainer` on a Hugging Face dataset
5. Inference evaluation

## Quick start

Open the notebook in Google Colab → **Runtime → Change runtime type → T4 GPU** → run all cells. Swap `MODEL_NAME` for any Unsloth-compatible model.

## Stack

Unsloth · TRL (SFTTrainer) · bitsandbytes · Transformers · Hugging Face datasets · PyTorch

## License

No license specified — for learning/reference use.