"""
Multi-Modal Hybrid Vision Module (A+B Fusion)
=============================================================================
Combines:
- Route A: RapidOCR local ONNX OCR (Zero-API, 100% offline text extraction from screenshot/img bytes)
- Route B: Cloud Multi-Modal Vision API (OpenAI GPT-4o, Claude 3.5, Qwen-VL, Gemini compatible via base64)
- Synthesis Pipeline:
  1. If post has image: extract raw image bytes / screenshot element.
  2. Run Route A (Local OCR): extracts all text / dialog / numbers / memes in image (<0.1s).
  3. If API mode is active & provider supports vision, optionally send image base64 for semantic visual description.
  4. Returns combined contextual string to feed into ContextualThinker.
"""
import io
import base64
import threading
import numpy as np
from PIL import Image

_OCR_LOCK = threading.Lock()
_OCR_ENGINE = None
_OCR_INIT_ATTEMPTED = False


def get_ocr_engine():
    """Thread-safe lazy loader for RapidOCR so app startup is instantaneous."""
    global _OCR_ENGINE, _OCR_INIT_ATTEMPTED
    if _OCR_INIT_ATTEMPTED:
        return _OCR_ENGINE
    with _OCR_LOCK:
        if _OCR_INIT_ATTEMPTED:
            return _OCR_ENGINE
        _OCR_INIT_ATTEMPTED = True
        try:
            from rapidocr_onnxruntime import RapidOCR
            _OCR_ENGINE = RapidOCR()
        except Exception:
            _OCR_ENGINE = None
        return _OCR_ENGINE


class HybridVision:
    @classmethod
    def is_ocr_available(cls) -> bool:
        return get_ocr_engine() is not None

    @classmethod
    def extract_local_ocr_text(cls, img_bytes: bytes) -> str:
        """Runs fast local RapidOCR on image bytes."""
        engine = get_ocr_engine()
        if not engine or not img_bytes:
            return ""
        try:
            pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            np_img = np.array(pil_img)
            result, _ = engine(np_img)
            if not result:
                return ""
            extracted_lines = [item[1].strip() for item in result if item and len(item) > 1 and item[1].strip()]
            return " ".join(extracted_lines)
        except Exception:
            return ""

    @classmethod
    def image_bytes_to_base64(cls, img_bytes: bytes) -> str:
        """Converts raw image bytes to data:image/jpeg;base64 string."""
        if not img_bytes:
            return ""
        encoded = base64.b64encode(img_bytes).decode("utf-8")
        return f"data:image/jpeg;base64,{encoded}"
