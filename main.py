import os
import json
from pathlib import Path
from typing import Dict, Any

from dotenv import load_dotenv
from google import genai


# =========================
# Env
# =========================
load_dotenv()  # .env 로드

API_KEY = os.getenv("GEMINI_API_KEY")
if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY not found in .env")


# =========================
# Model / Prompt
# =========================
MODEL_NAME = "gemini-2.5-flash"

PROMPT = """
You are an OCR + labeling engine specialized in Korean vehicle registration certificates (front side only).

Rules:
- Output MUST be valid JSON only. Do NOT include explanations, code blocks, or any extra text.
- If a value is not clearly visible in the image, set its "value" to an empty string "" and assign a low confidence between 0.0 and 0.3.
- Do NOT guess or infer missing values.
- Standardize dates to the "YYYY-MM-DD" format whenever possible.
- Remove all spaces from the vehicle registration number.
- Do NOT modify or rename any schema keys.

Return schema:
{
  "doc_type": "car_registration_front",
  "fields": {
    "first_registration_date": {"value":"", "confidence":0},
    "car_registration_number": {"value":"", "confidence":0},
    "car_kind": {"value":"", "confidence":0},
    "usage": {"value":"", "confidence":0},
    "car_name": {"value":"", "confidence":0},
    "model_code": {"value":"", "confidence":0},
    "manufacture_year": {"value":"", "confidence":0},
    "vin": {"value":"", "confidence":0},
    "engine_model": {"value":"", "confidence":0},
    "address1": {"value":"", "confidence":0},
    "owner_name": {"value":"", "confidence":0}
    "address2": {"value":"","confidence":0},
  },
  "raw_text": ""
}

Now extract and fill in the values from the attached Korean vehicle registration certificate image.

""".strip()


# =========================
# Utils
# =========================
def guess_mime_type(path: str) -> str:
    p = path.lower()
    if p.endswith(".png"):
        return "image/png"
    if p.endswith(".webp"):
        return "image/webp"
    return "image/jpeg"


# =========================
# Core
# =========================
def extract_car_registration_fields(image_path: str) -> Dict[str, Any]:
    client = genai.Client(api_key=API_KEY)

    img_bytes = Path(image_path).read_bytes()
    mime_type = guess_mime_type(image_path)

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            {
                "role": "user",
                "parts": [
                    {"text": PROMPT},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": img_bytes,
                        }
                    },
                ],
            }
        ],
        config={
            "response_mime_type": "application/json",
            "temperature": 0.0,
        },
    )

    # SDK 버전 차이 대응 파싱
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        try:
            text = response.candidates[0].content.parts[0].text.strip()
        except Exception as e:
            raise RuntimeError(f"No valid text in response: {e}")

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"Response is not valid JSON\n\n{text}\n\nError: {e}"
        )


# =========================
# Run
# =========================
if __name__ == "__main__":
    image_path = "KakaoTalk_20260120_154554617.jpg"
    result = extract_car_registration_fields(image_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))

    with open ("result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("result json saved")
