"""Processus isolé, interrompu par le parent au-delà du budget de lecture."""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def read_document_lines(model_path, image):
    import torch
    import pytesseract
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel

    layout = pytesseract.image_to_data(
        image, config="--psm 6", output_type=pytesseract.Output.DICT, timeout=10,
    )
    lines = defaultdict(list)
    for index, level in enumerate(layout["level"]):
        if level == 5:
            left, top, width, height = (layout[key][index] for key in ("left", "top", "width", "height"))
            line = tuple(layout[key][index] for key in ("block_num", "par_num", "line_num"))
            lines[line].append((left, top, left + width, top + height))
    crops = []
    for boxes in list(lines.values())[:24]:
        left, top, right, bottom = zip(*boxes)
        crops.append(image.crop((
            max(0, min(left) - 5), max(0, min(top) - 5),
            min(image.width, max(right) + 5), min(image.height, max(bottom) + 5),
        )))
    if not crops:
        return ""

    processor = TrOCRProcessor.from_pretrained(model_path, local_files_only=True)
    model = VisionEncoderDecoderModel.from_pretrained(model_path, local_files_only=True).eval()
    text = []
    with torch.inference_mode():
        for offset in range(0, len(crops), 4):
            pixels = processor(images=crops[offset:offset + 4], return_tensors="pt").pixel_values
            outputs = model.generate(pixel_values=pixels, max_new_tokens=32, num_beams=1)
            text.extend(processor.batch_decode(outputs, skip_special_tokens=True))
    return "\n".join(text).strip()


def read_with_smolvlm(model_path, image, prompt_name):
    import torch
    from transformers import AutoProcessor, AutoModelForImageTextToText
    from src.llm.prompts import load_prompt

    processor = AutoProcessor.from_pretrained(model_path, local_files_only=True, trust_remote_code=False)
    model = AutoModelForImageTextToText.from_pretrained(
        model_path, local_files_only=True, trust_remote_code=False, dtype=torch.float32,
    ).eval()
    instruction = load_prompt(prompt_name)["instruction"]
    messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": instruction}]}]
    prompt = processor.apply_chat_template(messages, add_generation_prompt=True)
    inputs = processor(
        text=prompt,
        images=[image],
        do_image_splitting=False,
        add_special_tokens=False,
        return_tensors="pt",
    )
    if inputs["input_ids"].shape[1] > 4096:
        raise ValueError("Contexte supérieur à 4096 tokens")
    with torch.inference_mode():
        out = model.generate(
            **inputs,
            max_new_tokens=64,
            do_sample=False,
            pad_token_id=processor.tokenizer.pad_token_id,
            max_time=24,
        )
    return processor.batch_decode(out[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--backend", choices=["smolvlm", "trocr"], default="smolvlm")
    parser.add_argument("--prompt", choices=["extract_work_order_v1", "read_machine_display_v1"], default="extract_work_order_v1")
    args = parser.parse_args()
    import torch
    from PIL import Image

    torch.set_num_threads(2)
    with Image.open(args.image) as source:
        image = source.convert("RGB")
    text = (read_document_lines(args.model, image) if args.backend == "trocr"
            else read_with_smolvlm(args.model, image, args.prompt))
    result = {"text": text, "model": Path(args.model).name, "backend": args.backend, "source": "local weights"}
    Path(args.output).write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    main()
