"""VLM à poids ouverts, strictement local. Aucun appel à un modèle hébergé."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from src.config import MODEL_MODE, ROOT, runtime_dir
from src.ingestion.pdf_parser import bounded_image, ocr, parse_observation
from src.mcp_server.client import Budget


def analyze_image(data, budget=None):
    budget = budget or Budget()
    image = bounded_image(data)
    text = ocr(image)
    observation = parse_observation(text)
    result = {"ocr": text, "observation": observation, "mode": "ocr", "needs_validation": True, "uncertainties": [], "vlm": None}
    if MODEL_MODE == "vlm":
        budget.consume_model()
        backend = os.getenv("ORDOPLAN_VLM_BACKEND", "smolvlm")
        default_path = "models/trocr" if backend == "trocr" else "models/vlm"
        model_path = Path(os.getenv("ORDOPLAN_VLM_PATH") or default_path)
        if not model_path.is_absolute():
            model_path = ROOT / model_path
        if not model_path.exists():
            result["uncertainties"].append("Poids VLM absents : lecture OCR seule, à valider")
        else:
            with tempfile.TemporaryDirectory(dir=runtime_dir()) as folder:
                image_path = Path(folder)/"input.png"
                output = Path(folder)/"result.json"
                image.thumbnail((1280, 1280))
                image.save(image_path)
                remaining = max(1, min(50, 58-(time.monotonic()-budget.started)))
                try:
                    prompt = "read_machine_display_v1" if observation["kind"] == "machine_display" else "extract_work_order_v1"
                    command = [
                        sys.executable, "-m", "src.llm.worker", "--model", str(model_path),
                        "--image", str(image_path), "--output", str(output),
                        "--prompt", prompt, "--backend", backend,
                    ]
                    subprocess.run(command, cwd=ROOT, check=True, timeout=remaining, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    vlm = json.loads(output.read_text())
                    parsed = parse_observation(vlm["text"], expected_kind=observation["kind"])
                    result["vlm"] = {**vlm, "observation": parsed}
                    if parsed["kind"] == "unknown":
                        result["uncertainties"].append("Le VLM n'a fourni aucun champ reconnu. Vérifiez la lecture OCR.")
                    elif observation["kind"] == "unknown":
                        result.update(observation=parsed, mode="vlm+ocr")
                        observation = parsed
                        result["uncertainties"].append("Lecture proposée par le VLM seul : validation des champs obligatoire.")
                    else:
                        result["mode"] = "vlm+ocr"
                        comparable = {
                            key: value for key, value in parsed.items()
                            if key != "kind" and value not in (None, "unknown")
                            and observation.get(key) not in (None, "unknown")
                        }
                        result["vlm"]["matching_fields"] = [key for key, value in comparable.items() if observation[key] == value]
                        if parsed["kind"] != observation["kind"] or any(observation[key] != value for key, value in comparable.items()):
                            result["uncertainties"].append("Désaccord OCR/VLM : validation des champs obligatoire")
                        if any(parsed.get(key) in (None, "unknown") for key, value in observation.items()
                               if value not in (None, "unknown")):
                            result["uncertainties"].append("Lecture VLM partielle : vérifiez les champs manquants.")
                except subprocess.TimeoutExpired:
                    result["uncertainties"].append("Délai VLM dépassé : OCR à valider.")
                except (subprocess.SubprocessError, ValueError, OSError, KeyError):
                    result["uncertainties"].append("Échec de la lecture VLM : OCR à valider.")
    else:
        result["uncertainties"].append("Profil CPU : OCR seul ; validation humaine obligatoire avant calcul")
    if observation["kind"] == "unknown":
        result["uncertainties"].append("Photographie illisible ou équipement non reconnu")
    if observation["kind"] == "machine_display" and observation["downtime_minutes"] is None:
        result["uncertainties"].append("Durée d'arrêt inconnue ; fournir une durée et un instant de début")
    budget.check()
    return result
