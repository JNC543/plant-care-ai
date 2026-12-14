 # Plant Care 智慧植物辨識照護系統（Raspberry Pi + Gemini）

| 項目 | 內容 |
| --- | --- |
| 課號 | BA5077 |
| 課程名稱 | AIoT產品發展實作 |
| 組別 | 第四組 |
| 姓名 | 楊芯宇、朱家昀、林沛潁、莊芷寧、方於 |
| 指導老師 | 劉書銘、陳炫碩 |

使用者（或 Raspberry Pi 鏡頭）拍下植物照片，系統透過 AI 辨識植物種類、觀察葉片外觀、判斷健康狀態，並給出新手也能照著做的照顧建議。

---

## 1. 問題與目標

**問題**
- 一般人養植物時，常看不出葉片變黃、斑點、枯萎是什麼問題，也不知道植物叫什麼名字，不知如何照顧。
- 想請教專家或自己查資料，需要花時間，而且不一定查得到對應的狀況。

**目標**
1. 拍一張照片，就能得到「植物辨識、外觀觀察、健康狀態、可能原因、照顧建議」五項分析。
2. 用 Raspberry Pi 與鏡頭完成「拍照 → 上傳 → AI 分析」的 IoT 流程，不必手動搬照片。
3. 回答要用繁體中文、簡單易懂；只依照片能看到的內容判斷，**不捏造植物特徵或環境數據**，也不會只靠照片就斷定植物生病。

## 2. AI 技術與使用方式

| 項目 | 說明 |
|---|---|
| AI 模型 | Google Gemini（多模態模型，可同時理解圖片與文字），透過 `generateContent` REST API 呼叫 |
| 使用方式 | 後端把照片與「系統提示詞」一起送給 Gemini，要求它只輸出固定格式的 JSON |
| 提示詞設計 | 規定五個分析項目、健康狀態只能是「看起來健康／有輕微異常／有明顯異常」三選一；照片沒有植物或看不清楚時，回報 `is_plant: false` 而不是硬猜（見 `app.py` 的 `SYSTEM_PROMPT`） |
| 結構化輸出 | 設定 `responseMimeType: application/json`，網頁可以穩定地把結果拆成各區塊顯示 |
| 模型名稱 | 預設 `gemini-flash-latest`，可在 `.env` 的 `GEMINI_MODEL` 更改，不需改程式 |

## 3. 系統架構

```mermaid
flowchart LR
    A[Raspberry Pi 5<br/>Camera Module 3] -- "rpicam-still 拍照<br/>pi/pi_capture.py" --> B
    U[使用者瀏覽器<br/>上傳照片] --> B
    B[Flask 後端<br/>app.py<br/>POST /api/analyze] -- "圖片 + 提示詞" --> C[Gemini API]
    C -- "JSON 分析結果" --> B
    B --> U
    B --> A
```

- **電腦端**：執行 `app.py`（Flask），同時提供網頁與 API。
- **Raspberry Pi 端**：執行 `pi/pi_capture.py`，拍照後把照片 POST 到同一個 API，並在終端機顯示結果。
- **網頁與 Pi 共用同一個 API**，所以兩條路徑得到的分析結果格式一致。
- **API Key 只存在電腦後端的 `.env`**，不會出現在前端程式碼，也不會上傳到 GitHub。

### API

| 路徑 | 方法 | 用途 |
|---|---|---|
| `/` | GET | 網頁介面 |
| `/api/health` | GET | 檢查後端狀態（只回報 Key 是否已設定，不會回傳 Key 本身） |
| `/api/analyze` | POST | 表單欄位 `image` 上傳 JPG／PNG／WebP（10 MB 以下），回傳分析 JSON |

所有 `/api/` 的錯誤一律回傳 JSON，並標示發生階段（`config`、`receive_image`、`call_gemini`、`parse_response`、`routing`、`server`），方便除錯。

## 4. 實作成果

已完成並實際操作過：

- ✅ 網頁上傳植物照片 → 後端 → Gemini → 網頁顯示五項分析結果
- ✅ Raspberry Pi 鏡頭拍照 → 上傳至後端 → AI 分析 → 結果顯示於 Pi 終端機
- ✅ 完整的錯誤處理：沒設定 Key、圖片格式或大小不符、Gemini 回傳錯誤、逾時、斷線、回覆格式異常，都會在畫面上顯示原因與階段
- ✅ 照片沒有植物時會明確告知，而不是亂猜

程式另提供 `pi_capture.py --loop 秒數` 參數，可讓 Pi 定時重複拍照分析。

### 目前限制

- 分析結果僅依照片外觀推測，**不能取代專業判斷**。
- 照片會傳送到 Google Gemini 進行分析，請勿上傳含個人隱私的畫面。
- 後端 API 沒有登入驗證，**只適合在自己的區域網路內使用**，不要直接公開到網際網路。
- 目前尚未保存歷史紀錄；未來可加入資料庫，記錄同一株植物的變化。

## 5. 硬體清單

| 項目 | 規格 |
|---|---|
| 主機 | Raspberry Pi 5 Model B／8GB，附 EDA 被動式散熱外殼 |
| 鏡頭 | Raspberry Pi 官方 Camera Module 3 廣角版（具自動對焦） |
| 排線 | Raspberry Pi 5 相機排線 300 mm |
| 儲存 | 128GB A2 記憶卡 |
| 其他 | 原廠電源、HDMI 線 |

## 6. 專案結構

```
plant-care-ai/
├── app.py              # Flask 後端：網頁 + /api/analyze + /api/health
├── index.html          # 網頁介面
├── requirements.txt    # 電腦端 Python 套件
├── .env.example        # API Key 設定範本（複製成 .env 後填入）
├── .gitignore          # 避免上傳 .env、venv 等
├── pi/
│   └── pi_capture.py   # Raspberry Pi：拍照並上傳
└── docs/               # 展示證據（截圖、Demo 影片）
```

## 7. 安裝與執行

### 電腦端（Windows 範例）

需要 Python 3.10 以上，作者使用 Python 3.12.6。

1. 下載本專案（GitHub 頁面 → Code → Download ZIP，解壓縮；或 `git clone`）。
2. 到 <https://aistudio.google.com/apikey> 申請免費的 Gemini API Key。
3. 開啟終端機，進入專案資料夾，建立虛擬環境並安裝套件：
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. 把 `.env.example` 複製一份並改名為 `.env`，把 `GEMINI_API_KEY` 換成自己的 Key。
5. 啟動：
   ```
   python app.py
   ```
6. 瀏覽器開啟 <http://127.0.0.1:5000>。頁面上方出現「後端連線正常 ｜ API Key 已設定」即可上傳照片。
7. 終端機會顯示 `Running on http://電腦IP:5000`，Pi 會用到這個 IP（也可用 `ipconfig` 查看）。

> macOS／Linux 啟用虛擬環境的指令是 `source venv/bin/activate`。

### Raspberry Pi 端

需使用 Raspberry Pi OS（Bookworm 或更新版本），系統已內建 `rpicam-still` 與 Python 3。

1. 接好鏡頭並開機，連上**與電腦相同的 Wi-Fi**。
2. 確認鏡頭正常：
   ```
   rpicam-hello --list-cameras
   ```
3. 取得程式：
   ```
   git clone https://github.com/<你的GitHub帳號>/<專案名稱>.git
   cd <專案名稱>
   ```
4. 若沒有 `requests`：`sudo apt install python3-requests`
5. 先確認連得到電腦（電腦的 `app.py` 要先開著）：
   ```
   curl http://<電腦IP>:5000/api/health
   ```
6. 拍照並分析：
   ```
   python3 pi/pi_capture.py --server http://<電腦IP>:5000
   ```
   照片會存到 `~/plant_photos/`。

其他用法：

```
python3 pi/pi_capture.py --image test.jpg --server http://<電腦IP>:5000   # 不拍照，直接送現有照片
python3 pi/pi_capture.py --loop 600 --server http://<電腦IP>:5000         # 每 10 分鐘拍一次
```

### 常見問題

| 現象 | 處理 |
|---|---|
| `ModuleNotFoundError: No module named 'requests'` | 確認已啟用虛擬環境，再執行 `pip install -r requirements.txt` |
| 頁面顯示「API Key 未設定」 | 確認 `.env` 檔名正確、內容為 `GEMINI_API_KEY=...`，修改後要重新啟動 `app.py` |
| Gemini 錯誤 404 | 模型名稱已更換，修改 `.env` 的 `GEMINI_MODEL` |
| Gemini 錯誤 429 | 超過免費額度，稍後再試 |
| Pi 連不上電腦 | 確認同一個 Wi-Fi、IP 正確、Windows 防火牆允許 5000 埠（私人網路）；學校網路若禁止裝置互連，可改用手機熱點 |
| Pi 拍照失敗 | 關機後重新插緊相機排線，再用 `rpicam-hello --list-cameras` 確認 |

## 8. 展示證據

| 證據 | 檔案／連結 |
|---|---|
| 網頁分析結果 | ![web_result_test.mp4](./evidence/web_result_test.mp4) |
| Raspberry Pi 終端機拍照 | ![evidence/pi_plant_photo](./evidence/pi_plant_photo.jpg) |
| Demo 影片（完整操作流程） | 【[(https://youtu.be/CYadTbmiCHA](https://youtu.be/CYadTbmiCHA))】 |

## 9. 授權與注意事項

- 請勿將 `.env` 或 API Key 上傳到 GitHub；若不慎外洩，請立刻到 Google AI Studio 刪除該 Key 並重新申請。
- 本專案為課程作品，AI 的判斷僅供參考。
