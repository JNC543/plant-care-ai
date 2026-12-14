#!/usr/bin/env python3
"""
Raspberry Pi 拍照並上傳到植物分析網站

用法：
  python3 pi_capture.py                          # 拍一張，送出分析
  python3 pi_capture.py --loop 600               # 每 600 秒拍一次
  python3 pi_capture.py --image test.jpg         # 不拍照，直接送現有照片（測試網路用）
  python3 pi_capture.py --server http://192.168.2.253:5000

需求：Raspberry Pi OS（內建 rpicam-still）與 requests
      若缺 requests：sudo apt install python3-requests
"""

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

# 電腦（執行 app.py 的那台）的 IP；重新連線後 IP 可能改變，要用 ipconfig 確認
DEFAULT_SERVER = "http://192.168.2.253:5000"
SAVE_DIR = Path.home() / "plant_photos"


def capture(path: Path) -> None:
    """用 rpicam-still 拍照。Camera Module 3 有自動對焦，所以拍照時觸發一次對焦。"""
    cmd = [
        "rpicam-still",
        "-o", str(path),
        "--width", "2304", "--height", "1296",  # 縮小尺寸，上傳較快，也夠 AI 辨識
        "-q", "90",
        "-t", "2500",                # 預覽 2.5 秒，讓曝光與對焦穩定
        "--autofocus-on-capture",
        "--nopreview",
    ]
    print("拍照中…")
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except FileNotFoundError:
        sys.exit("找不到 rpicam-still，請確認使用的是 Raspberry Pi OS（Bookworm 或更新版本）。")
    except subprocess.CalledProcessError as e:
        sys.exit(f"拍照失敗：\n{e.stderr}\n請檢查相機排線是否插緊（藍色端朝向正確），並執行 rpicam-hello --list-cameras 確認。")
    print(f"已儲存：{path}")


def upload(server: str, path: Path) -> None:
    url = server.rstrip("/") + "/api/analyze"
    print(f"上傳到 {url}，AI 分析約需 5–20 秒…")
    try:
        with open(path, "rb") as f:
            resp = requests.post(url, files={"image": (path.name, f, "image/jpeg")}, timeout=120)
    except requests.ConnectionError:
        sys.exit("連不上電腦。請確認：① 電腦的 app.py 正在執行 ② Pi 與電腦在同一個 Wi-Fi "
                 "③ IP 正確 ④ Windows 防火牆允許 5000 埠。")
    except requests.Timeout:
        sys.exit("等待逾時，請稍後再試。")

    try:
        data = resp.json()
    except ValueError:
        sys.exit(f"伺服器回傳的不是 JSON（HTTP {resp.status_code}）：{resp.text[:200]}")

    if not data.get("ok"):
        sys.exit(f"分析失敗（階段：{data.get('stage')}）：{data.get('error')}\n{data.get('detail', '')}")

    show(data["result"])


def show(r: dict) -> None:
    print("\n" + "=" * 40)
    if r.get("is_plant") is False:
        print("沒有辨識到植物：", r.get("note", ""))
        return
    ident = r.get("identification", {})
    health = r.get("health", {})
    print("植物：", ident.get("best_guess", "無法確定"), f"（信心：{ident.get('confidence', '-')}）")
    print("健康狀態：", health.get("status", "-"))
    print("判斷依據：", health.get("basis", ""))
    for title, key in [("外觀觀察", "appearance"), ("可能原因", "possible_causes"), ("照顧建議", "care_advice")]:
        items = r.get(key) or []
        if items:
            print(f"\n{title}：")
            for i in items:
                print("  -", i)
    print("=" * 40)


def main() -> None:
    ap = argparse.ArgumentParser(description="拍照並上傳到植物分析網站")
    ap.add_argument("--server", default=DEFAULT_SERVER, help="後端網址，例如 http://192.168.2.253:5000")
    ap.add_argument("--image", help="直接上傳這張現有照片，不拍照")
    ap.add_argument("--loop", type=int, metavar="秒", help="每隔幾秒自動拍照分析一次")
    args = ap.parse_args()

    SAVE_DIR.mkdir(exist_ok=True)

    while True:
        if args.image:
            path = Path(args.image)
            if not path.exists():
                sys.exit(f"找不到檔案：{path}")
        else:
            path = SAVE_DIR / f"plant_{datetime.now():%Y%m%d_%H%M%S}.jpg"
            capture(path)
        upload(args.server, path)

        if not args.loop or args.image:
            break
        print(f"\n{args.loop} 秒後再拍一次（Ctrl+C 結束）")
        time.sleep(args.loop)


if __name__ == "__main__":
    main()
