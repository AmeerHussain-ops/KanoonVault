"""Test dual OCR on a sample image. Usage: py -3.10 scripts/test_dual_ocr.py [image_path]"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # loads .env via config._load_dotenv

from services.ocr_service import (
    PADDLE_AVAILABLE,
    _ocr_local,
    _ocr_vision_llm,
    _read_image,
    get_ocr_engine,
    vision_ocr_available,
)

img = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "scripts" / "ocr_test_image.png"
if not img.exists():
    print("ERROR: image not found:", img)
    sys.exit(1)

print("=" * 60)
print("Engine:", get_ocr_engine())
print("Paddle available:", PADDLE_AVAILABLE)
print("Vision OCR on (sends the image out):", vision_ocr_available())
print("=" * 60)

data = img.read_bytes()
ext = img.suffix.lower()


def show(title, text):
    print(f"\n--- {title} ---\n")
    print(text[:4000] if text else "(empty)")
    if text and len(text) > 4000:
        print(f"\n... [{len(text)} chars total]")


local = _ocr_local(data)
show("Local OCR", local.text)
if local.unclear:
    show("Lines too unclear to use", "\n".join(local.unclear))
if vision_ocr_available():
    vision, problem = _ocr_vision_llm(data, ext)
    show("Vision OCR", vision or problem)

final, warnings, _ = _read_image(data, ext, "Image")
show("Text kept", final)
print("\n--- Warnings ---\n")
print("\n".join(warnings) or "(none)")
print("\nDone. Chars:", len(final))
