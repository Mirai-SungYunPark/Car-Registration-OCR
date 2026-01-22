import os
import json
import uuid
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

from dotenv import load_dotenv
from google import genai
import logging

# =======================
# Logging Setup (26.01.22)
# =======================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("registration-ocr")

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
    "owner_name": {"value":"", "confidence":0},
    "address2": {"value":"","confidence":0}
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


def safe_get_usage_dict(response) -> Dict[str, Any]:
    """
    SDK 버전 차이 대응: usage_metadata 를 dict로 최대한 안전하게 변환
    """
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return {}

    if hasattr(usage, "model_dump"):
        try:
            return usage.model_dump()
        except Exception:
            pass

    if isinstance(usage, dict):
        return usage

    keys = [
        "prompt_token_count",
        "candidates_token_count",
        "total_token_count",
        "thoughts_token_count",
        "tool_use_prompt_token_count",
        "cached_content_token_count",
    ]
    out: Dict[str, Any] = {}
    for k in keys:
        v = getattr(usage, k, None)
        if v is not None:
            out[k] = v
    return out


def try_count_tokens(client: genai.Client, model: str, contents: Any) -> Optional[int]:
    """
    요청 전 입력 토큰을 추정(가능하면). 실패 가능하니 optional 처리.
    """
    try:
        ct = client.models.count_tokens(model=model, contents=contents)
        total = getattr(ct, "total_tokens", None)
        if isinstance(total, int):
            return total
    except Exception as e:
        logger.warning(f"count_tokens failed: {e}")
    return None


def _as_int(v: Any) -> int:
    try:
        return int(v)
    except Exception:
        return 0


def split_usage_io(usage: Dict[str, Any]) -> Dict[str, Any]:
    """
    usage_metadata를 '입력/출력 2분화'로 보기 좋게 정리.

    전제:
    - candidates_token_count = 출력(생성) 토큰
    - total_token_count = 전체 토큰(입력+출력) 인 경우가 많음
      => input_total ≈ total - gen

    주의:
    - 멀티모달(이미지) 토큰/시스템 토큰이 prompt_token_count에 안 잡히고
      total에만 반영되는 케이스가 있어 input_other 로 빠질 수 있음.
    - cached_content_token_count는 SDK에 따라 prompt에 포함/미포함이 섞일 수 있어
      breakdown 용도로만 표시.
    """
    prompt = _as_int(usage.get("prompt_token_count"))
    gen = _as_int(usage.get("candidates_token_count"))
    total = _as_int(usage.get("total_token_count"))
    cached = _as_int(usage.get("cached_content_token_count"))
    thoughts = _as_int(usage.get("thoughts_token_count"))
    tool_prompt = _as_int(usage.get("tool_use_prompt_token_count"))

    input_total = max(total - gen, 0) if total else 0

    # 입력 breakdown: 알려진 텍스트 프롬프트(prompt) + cached(있다면) + 나머지(이미지/시스템 등)
    # cached가 prompt에 포함되는 구현도 있어서, input_other는 참고치(0 미만 방지)
    input_other = max(input_total - prompt - cached, 0) if input_total else 0

    return {
        "input": {
            "total": input_total,
            "prompt_text": prompt,
            "cached": cached,
            "other": input_other,
            "thoughts": thoughts,
            "tool_prompt": tool_prompt,
        },
        "output": {
            "total": gen,
        },
        "total": total,
        "raw": usage,
    }


def format_usage_io(io: Dict[str, Any]) -> str:
    """
    한 줄 로그용: INPUT / OUTPUT 2분화
    """
    inp = io.get("input", {}) or {}
    out = io.get("output", {}) or {}

    parts_in = [
        f"total={inp.get('total', 0)}",
        f"prompt_text={inp.get('prompt_text', 0)}",
    ]
    if inp.get("cached", 0):
        parts_in.append(f"cached={inp.get('cached', 0)}")
    if inp.get("other", 0):
        parts_in.append(f"other={inp.get('other', 0)}")
    if inp.get("thoughts", 0):
        parts_in.append(f"thoughts={inp.get('thoughts', 0)}")
    if inp.get("tool_prompt", 0):
        parts_in.append(f"tool_prompt={inp.get('tool_prompt', 0)}")

    parts_out = [f"total={out.get('total', 0)}"]

    return f"INPUT(tokens: {' | '.join(parts_in)}) / OUTPUT(tokens: {' | '.join(parts_out)}) / ALL(total={io.get('total', 0)})"


# =========================
# Core
# =========================
def extract_car_registration_fields(image_path: str) -> Dict[str, Any]:
    request_id = f"{datetime.now():%Y%m%d%H%M%S}_{uuid.uuid4().hex[:6]}"
    t0 = time.time()

    client = genai.Client(api_key=API_KEY)

    img_bytes = Path(image_path).read_bytes()
    mime_type = guess_mime_type(image_path)

    contents = [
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
    ]

    # --- 사전 토큰 계산(가능하면)
    estimated_input_token = try_count_tokens(client, MODEL_NAME, contents)
    logger.info(
        f"[{request_id}] request_start model={MODEL_NAME} "
        f"image={Path(image_path).name} bytes={len(img_bytes)} "
        f"estimated_input_tokens={estimated_input_token}"
    )

    # --- 모델 호출
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=contents,
        config={
            "response_mime_type": "application/json",
            "temperature": 0.0,
        },
    )

    # --- 사용량 측정 + 입력/출력 2분화 로그
    usage_dict = safe_get_usage_dict(response)
    elapsed_ms = int((time.time() - t0) * 1000)

    if usage_dict:
        io = split_usage_io(usage_dict)
        logger.info(f"[{request_id}] usage {format_usage_io(io)} elapsed_ms={elapsed_ms}")
        # 필요하면 raw도 남기고 싶을 때만(기본은 주석)
        # logger.debug(f"[{request_id}] usage_raw={io.get('raw')}")
    else:
        logger.info(f"[{request_id}] usage INPUT(tokens:N/A) / OUTPUT(tokens:N/A) elapsed_ms={elapsed_ms}")

    # --- 응답 파싱
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        try:
            text = response.candidates[0].content.parts[0].text.strip()
        except Exception as e:
            raise RuntimeError(f"No valid text in response: {e}")

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Response is not valid JSON\n\n{text}\n\nError: {e}")


# =========================
# Run
# =========================
if __name__ == "__main__":
    image_path = "KakaoTalk_20260115_092134491.jpg"
    result = extract_car_registration_fields(image_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))

    with open("result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("result json saved")
