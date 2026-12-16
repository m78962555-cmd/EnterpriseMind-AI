# EnterpriseMind AI｜企業智慧知識庫與流程自動化平台

**v1.0.0 本機展示版**　以模擬精密工廠為例，讓員工用繁體中文核對部門規定，讓倉管在確認缺口後下載補貨表。所有人員、庫存、交易與規章均為合成資料。

[五分鐘面試示範](DEMO.md) · [PowerPoint 簡報](demo/EnterpriseMind.pptx) · [補貨範例](demo/Replenishment.xlsx) · [逐題評測](TOPICS.md)

## 案件編號要等多久？

同樣問案件編號，客訴要在一個工作天內告知，請購則在受理後兩個工作天提供。系統同時列出[客訴追蹤](knowledge_base/documents/QA/QA-SOP-003.md)和[採購需求申請](knowledge_base/documents/PU/PU-SOP-001.md)的第 4 段。若改問編號位數，兩份文件都沒說明，助理會提示查無依據。

## 系統架構

```mermaid
flowchart TD
  Web["HTML 與 JavaScript 網頁"] --> API["Python 本機服務"]
  API --> Doc["自動搜尋文件"]
  API --> Report["營運報表與補貨"]
  Files["40 份模擬 SOP"] --> Doc
  Doc --> Vec["向量檢索與流程比對"]
  Vec --> Pick["本機 Qwen 選擇段落"]
  Pick --> Ref["核對引文或提示查無依據"]
  Report --> Intent["規則與本機模型辨識意圖"]
  Intent --> SQL["固定 SQL 查詢 PostgreSQL 唯讀檢視表"]
  SQL --> Table["彙總報表"]
  SQL --> Preview["低庫存預覽"]
  Preview --> Confirm{"確認後快照仍一致？"}
  Confirm -->|是| Excel["產生 Excel"]
  Confirm -->|否| Preview
```

- **文件檢索**採用檢索增強生成（Retrieval-Augmented Generation，RAG）。Ollama 執行 qwen3-embedding:0.6b 和 qwen3.5:4b。自動搜尋從 200 段原文選出最多十個候選，模型回傳段落序號，由後端顯示原文。單份文件對話另走生成模式。
- **營運報表**以八張表共 12,488 筆模擬資料為基礎。助理報表只允許預先定義的查詢。模型無法任意執行 SQL。一般營運總覽另由後端固定查詢讀取資料。
- **補貨匯出**在同一預覽任務首次確認時重新核對快照。模擬資料日為 2026-12-14，20 項商品合計缺口 732 件。系統不下單。
- **驗證範圍**為單機展示。v0.9.2 的 80 題已知文件問題中，79 題包含所有必要來源，65 題引用完全相符。v1.0.0 沿用該版問答邏輯。題庫參與過調整，未測正式多人環境。

## 不需模型即可驗證

下載並解壓縮專案後，可直接閱讀 [40 份模擬規章](knowledge_base/INDEX.md)，或打開簡報和 Excel 比對 EM-021 的補貨缺口。這項商品現有 3 件，安全量 88 件，因此需補 85 件。

在 Windows 的專案根目錄使用 Python 3.12。首次安裝套件需要網路，測試本身無須啟動 PostgreSQL 或 Ollama。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe check_offline.py
~~~

[檢查程式](check_offline.py) 驗證文件與引文、模擬模型回覆、編號格式、檔案連結，以及補貨表各列的數量。[持續整合設定](.github/workflows/offline.yml) 在 Windows 執行同一組檢查。完整服務的安裝、模型評測與資料庫測試見 [Windows 建置說明](SETUP.md)。

## 程式導覽

| 面試時可以追問的問題 | 對應實作 |
|---|---|
| 兩份規章有相同欄位，如何避免誤引？ | [候選排序與跨文件核對](app/retrieval.py) |
| 如何限制模型可以使用的資料？ | [固定報表查詢](app/reports.py) 和 [唯讀檢視表](database/004_reports.sql) |
| 如果確認前有人更改了庫存呢？ | [快照比對與重複下載](app/replenishment.py) |
| 怎麼知道問題出在搜尋還是選段？ | [逐段核對測試](app/eval_retrieval.py) 和 [失敗案例](TOPICS.md) |

此作品為 AI 輔助開發的本機單人展示。使用者角色為模擬設定，未實作正式登入、多人隔離或採購下單。請勿公開部署或放入真實公司資料。
