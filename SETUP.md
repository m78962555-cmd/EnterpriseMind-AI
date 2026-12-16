# Windows 本機建置

若只想檢視成果或跑離線測試，請從 [首頁](README.md) 開始。以下完整環境使用 Python 3.12、PostgreSQL 18 和本機 Ollama。請使用獨立的模擬資料庫，不要對正式資料庫執行初始化。

## 1. 準備環境

依首頁建立 .venv 和安裝套件。將 PostgreSQL 服務啟動在 127.0.0.1 的 5432 埠。若使用可攜式安裝，啟動器會在專案的上一層尋找 pgsql/bin/postgres.exe 與 EnterpriseLocal/data。若已有執行中的 PostgreSQL，可直接沿用該服務。

在全新 PostgreSQL 環境，以管理員身分透過 psql 連至 postgres，逐行執行以下指令。第二行使用 psql 的互動密碼提示。已建立同名角色或資料庫時，先確認用途與權限，不重建或覆寫。

~~~text
CREATE ROLE enterprise_app LOGIN;
\password enterprise_app
CREATE DATABASE enterprise_ai OWNER enterprise_app;
~~~

在專案的上一層建立 EnterpriseLocal，限制為本機操作帳號可讀。將剛設定的密碼存為 enterprise_app.txt，報表初始化另需本機 postgres 密碼檔 admin.txt。使用 UTF-8 純文字且不含 BOM，兩檔都留在儲存庫外。資料庫使用者須能建立資料表與測試結構。此配置限本機示範。

## 2. 依相依順序建立資料

在專案根目錄逐行執行。遇到錯誤就停下確認連線與權限。前三個命令建立合成資料。第四個命令僅供首次設定，建立 em_report_reader、五個檢視表及 EnterpriseLocal/em_report_reader.txt，已有報表帳號時不要重跑。

~~~powershell
.\.venv\Scripts\python.exe -m database.staff
.\.venv\Scripts\python.exe -m database.inventory
.\.venv\Scripts\python.exe -m database.orders
.\.venv\Scripts\python.exe -m database.setup_reports
.\.venv\Scripts\python.exe -m unittest discover -s tests
~~~

## 3. 啟動與驗證

雙擊 Start-UI.cmd 開啟 [本機介面](http://127.0.0.1:8750/)。雙擊 Start-AI.cmd 啟動獨立的 Ollama 服務，使用 127.0.0.1 的 11435 埠。首次啟動需連網取得模型與執行檔，資料存放於專案外的 AI-Models。保留服務視窗。首次問答需要建立向量索引。

依 [五分鐘腳本](DEMO.md) 核對答案。若資料庫無法連線，先檢查 5432 埠、資料庫名稱與密碼檔。若模型未就緒，請在安裝帳號下確認模型視窗及 11435 埠。只有網頁啟動時，仍可使用已連線的資料庫與原始文件。

## 4. 重跑模型評測

每次執行一項，避免同時推論影響計時。評測器會將有錯誤的題目計為失敗，執行環境異常時應先排除連線問題。

~~~powershell
.\.venv\Scripts\python.exe -m app.eval_retrieval
.\.venv\Scripts\python.exe -m app.eval_quality
.\.venv\Scripts\python.exe -m app.eval_evidence
.\.venv\Scripts\python.exe -m app.eval_evidence --topics
~~~

依序測試早期 100 題、綜合 41 題、文件 24 題與跨部門 16 題。第一組在終端機顯示統計，其他組在專案根目錄產生以 -latest.md 結尾的報告，未全數通過時結束碼為 1。各組曾用於開發，不能合併成獨立測試準確率。
