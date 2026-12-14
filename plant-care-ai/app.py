"""
AI 智慧植物辨識與健康分析 - 後端 (Flask)

設計重點：
1. 網頁與後端在同一個 Flask 專案，前端不會再打到錯誤的伺服器。
2. 所有 /api/ 開頭的路徑，不管出什麼錯，一律回傳 JSON（不會再回 HTML）。
3. Gemini API Key 只存在後端的 .env，不會出現在前端。
4. 每個錯誤都會標示發生在哪個階段 (stage)，方便除錯。
"""

import base64
import json
import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# ---------- 設定 ----------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
# 模型名稱放在 .env，Google 改名時不用改程式
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip()
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

MAX_IMAGE_MB = 10
ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_MB * 1024 * 1024 + 1024 * 100

# ---------- 提示詞（沿用組員撰寫的內容，並加上固定輸出格式） ----------
SYSTEM_PROMPT = """你是一個「AI 智慧植物辨識與健康分析助手」。
本專題透過植物照片，協助使用者辨識植物種類、觀察植物健康狀態，並提供適當的照顧建議。

請依照以下項目分析使用者上傳的植物照片：
一、植物辨識：判斷植物可能的名稱及種類。如果無法確定，請列出可能的種類，不要隨意猜測。
二、植物外觀觀察：觀察葉片的顏色、形狀及外觀，注意是否有黃葉、枯葉、斑點、破損或其他異常。
三、健康狀態分析：根據照片判斷植物目前的外觀狀態，只能分成「看起來健康」、「有輕微異常」、「有明顯異常」三種，並說明判斷依據。
四、可能原因：根據觀察到的異常列出可能原因（例如水分不足、光照不適、病蟲害或其他因素）。不要只憑照片就斷定植物生病。
五、照顧建議：提供具體、容易執行的照顧方式，說明使用者接下來可以做什麼。如果資訊不足，請提出需要補充的問題。

規則：
- 請使用繁體中文回答，內容清楚、簡單，讓沒有植物照護經驗的人也能理解。
- 只能根據照片中能觀察到的資訊進行分析，不可捏造植物特徵或環境數據。
- 如果照片中沒有植物，或看不清楚，請把 is_plant 設為 false 並在 note 說明原因，其他欄位可留空。

請只輸出一個 JSON 物件，不要加任何其他文字或 markdown，格式如下：
{
  "is_plant": true,
  "note": "補充說明，例如照片不清楚、沒有植物等；沒有就留空字串",
  "identification": {
    "best_guess": "最可能的植物名稱，無法確定就寫「無法確定」",
    "candidates": ["其他可能的種類"],
    "confidence": "高 / 中 / 低",
    "reason": "辨識依據"
  },
  "appearance": ["外觀觀察 1", "外觀觀察 2"],
  "health": {
    "status": "看起來健康 / 有輕微異常 / 有明顯異常",
    "basis": "判斷依據"
  },
  "possible_causes": ["可能原因 1", "可能原因 2"],
  "care_advice": ["照顧建議 1", "照顧建議 2"],
  "follow_up_questions": ["需要使用者補充的問題"]
}"""


# ---------- 工具函式 ----------
def error_response(stage, message, status=500, detail=None):
    """統一的 JSON 錯誤格式。stage 代表錯誤發生在哪個步驟。"""
    body = {"ok": False, "stage": stage, "error": message}
    if detail:
        body["detail"] = str(detail)[:500]
    print(f"[ERROR] stage={stage} status={status} msg={message} detail={detail}")
    return jsonify(body), status


def sniff_mime(data: bytes):
    """用檔案開頭的位元組判斷圖片格式，不單靠副檔名。"""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def extract_json(text: str):
    """把模型回覆解析成 dict；容忍被 ```json 包起來的情況。"""
    text = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    return json.loads(text)


# ---------- 頁面 ----------
@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


# ---------- API ----------
@app.get("/api/health")
def health():
    """檢查後端狀態；只回報 Key 是否存在，不會洩漏 Key。"""
    return jsonify(
        {
            "ok": True,
            "api_key_configured": bool(GEMINI_API_KEY),
            "model": GEMINI_MODEL,
            "max_image_mb": MAX_IMAGE_MB,
        }
    )


@app.post("/api/analyze")
def analyze():
    # 階段 1：檢查 API Key
    if not GEMINI_API_KEY:
        return error_response(
            "config",
            "後端沒有讀到 GEMINI_API_KEY，請確認 .env 檔案存在且內容正確，然後重新啟動伺服器。",
            500,
        )

    # 階段 2：接收圖片
    file = request.files.get("image")
    if file is None or file.filename == "":
        return error_response("receive_image", "沒有收到圖片，請先選擇一張植物照片。", 400)

    image_bytes = file.read()
    if not image_bytes:
        return error_response("receive_image", "圖片檔案是空的。", 400)

    mime = sniff_mime(image_bytes)
    if mime not in ALLOWED_MIME:
        return error_response(
            "receive_image", "不支援的圖片格式，請使用 JPG、PNG 或 WebP。", 400
        )
    print(f"[INFO] 收到圖片：{file.filename}，{len(image_bytes) / 1024:.0f} KB，{mime}")

    # 階段 3：呼叫 Gemini
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "inlineData": {
                            "mimeType": mime,
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    },
                    {"text": "請分析這張植物照片，並依規定的 JSON 格式回答。"},
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
            "maxOutputTokens": 8192,
        },
    }

    try:
        resp = requests.post(
            GEMINI_URL.format(model=GEMINI_MODEL),
            headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        )
    except requests.Timeout:
        return error_response("call_gemini", "呼叫 Gemini 逾時，請稍後再試。", 504)
    except requests.RequestException as e:
        return error_response(
            "call_gemini", "無法連線到 Gemini，請檢查網路連線。", 502, detail=e
        )

    if resp.status_code != 200:
        try:
            g_err = resp.json().get("error", {})
            g_msg = g_err.get("message", resp.text)
        except ValueError:
            g_msg = resp.text
        hints = {
            400: "請求格式有問題，或 API Key 無效。請確認 Key 是否複製完整。",
            403: "API Key 沒有權限，或所在地區 / 專案不允許使用。",
            404: f"找不到模型「{GEMINI_MODEL}」，請到 .env 修改 GEMINI_MODEL。",
            429: "超過免費額度或請求太頻繁，請稍等一下再試。",
        }
        return error_response(
            "call_gemini",
            f"Gemini 回傳錯誤 (HTTP {resp.status_code})。"
            + hints.get(resp.status_code, ""),
            502,
            detail=g_msg,
        )

    # 階段 4：解析 Gemini 的回覆
    try:
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            block = (data.get("promptFeedback") or {}).get("blockReason", "未知")
            return error_response(
                "parse_response", f"Gemini 沒有產生內容（可能被安全機制擋下：{block}）。", 502
            )
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        result = extract_json(text)
    except (ValueError, KeyError, TypeError) as e:
        return error_response(
            "parse_response", "無法解析 Gemini 的回覆格式，請再按一次分析。", 502, detail=e
        )

    return jsonify({"ok": True, "result": result})


# ---------- 錯誤處理：/api/ 一律回 JSON ----------
@app.errorhandler(HTTPException)
def handle_http_error(e):
    if request.path.startswith("/api/"):
        if e.code == 413:
            return error_response(
                "receive_image", f"圖片太大，請使用 {MAX_IMAGE_MB} MB 以下的照片。", 413
            )
        return error_response("routing", f"{e.code} {e.name}", e.code)
    return e


@app.errorhandler(Exception)
def handle_unexpected_error(e):
    if request.path.startswith("/api/"):
        return error_response("server", "後端發生未預期的錯誤。", 500, detail=repr(e))
    raise e


if __name__ == "__main__":
    print("=" * 50)
    print(f"Gemini API Key：{'已設定' if GEMINI_API_KEY else '【未設定】請建立 .env'}")
    print(f"使用模型：{GEMINI_MODEL}")
    print("開啟網頁：http://127.0.0.1:5000")
    print("=" * 50)
    # host=0.0.0.0 讓同一個 Wi-Fi 的 Raspberry Pi 之後也能連進來
    app.run(host="0.0.0.0", port=5000, debug=False)
