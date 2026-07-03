# Legal QA RAG (Luat Hai quan)

## 0) Chay nhanh bang script

Mo PowerShell trong thu muc project va chay:

```powershell
cd "C:\Users\YOGA\OneDrive - Truong DH CNTT - University of Information Technology\Tai lieu\New project"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\run.ps1
```

Hoac CMD:

```bat
cd /d "C:\Users\YOGA\OneDrive - Truong DH CNTT - University of Information Technology\Tai lieu\New project"
run.bat
```

Tuy chon:

```powershell
.\run.ps1 -WithOcr     # cai OCR trong virtual env truoc khi chay
.\run.ps1 -SkipInstall  # bo buoc pip install
```

## 1) Thanh phan

- Backend: FastAPI
- Frontend: HTML/CSS/JavaScript
- CSDL: SQLite
- RAG: tim kiem dieu/khoan bang keyword ranking
- Ho tro file: .docx, .txt, .pdf text, .pdf scan (OCR fallback)

## 2) Cau truc

- backend/app: main.py, database.py, parser.py, ingest.py, retrieval.py, schemas.py, config.py
- backend/data: metadata.json, raw/
- frontend: index.html, app.js, style.css

## 3) Cach cai dat (khi chay tay)

```powershell
cd "C:\Users\YOGA\OneDrive - Truong DH CNTT - University of Information Technology\Tai lieu\New project\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Neu co PDF scan:

```powershell
pip install -r requirements-ocr.txt
```

## 4) Cai OCR tren Windows (bat buoc cho pdf scan)

1) Cai Tesseract OCR
- tai tai: https://github.com/UB-Mannheim/tesseract/wiki
- chon ban MSI x64
- bat chon Add to PATH hoac them thu muc C:\Program Files\Tesseract-OCR vao PATH

2) Cai Poppler
- tai tai: https://github.com/oschwartz10612/poppler-windows/releases
- giai nen va them thu muc bin vao PATH

Kiem tra:

```powershell
where tesseract
where pdfinfo
```

## 4.1) Cai cong cu doc file .doc

Phần `.doc` cũ cần đọc tốt nhất là có LibreOffice hoặc antiword/catdoc.

### Cách 1 (đề xuất): LibreOffice (miễn phí, ổn định)
- Tải tại: https://www.libreoffice.org/download/
- Cài xong mở một lần rồi tắt.
- Nếu backend vẫn chưa nhận:
```powershell
where soffice
where soffice.exe
```
- Nếu không thấy, thêm thủ công PATH:
```powershell
$env:Path += ";C:\Program Files\LibreOffice\program"
[Environment]::SetEnvironmentVariable("Path", $env:Path, "User")
```
  Nếu bạn muốn thử cài tự động qua winget:
  ```powershell
  Get-Command winget -ErrorAction SilentlyContinue
  winget install --id TheDocumentFoundation.LibreOffice --exact --accept-source-agreements --accept-package-agreements
  ```
  (nếu `Get-Command winget` không thấy, mở Microsoft Store cài **App Installer** rồi thử lại)

### Cách 2: antiword / catdoc
- Có thể cài qua gói GnuWin32 (khá cũ) hoặc bản build trên web.
- Dự phòng khi không dùng LibreOffice.
- Sau khi có `antiword.exe` hoặc `catdoc.exe`, cần có trong PATH.

Kiểm tra:
```powershell
where antiword
where catdoc
```

### Nếu bây giờ chưa cài được gì
- Mở file `.doc` bằng Word/LibreOffice, xuất lại thành `.docx` rồi bỏ lại `backend/data/raw/`.
- Cách này sạch và nhanh nhất để tránh lỗi parse.

### Kiểm tra lỗi font cho DOCX

- Nếu DOCX vẫn bị lỗi tiếng Việt (vẫn xuất hiện `Ã`, `â`, `CHNH`, `C?`...), đó thường là file gốc đã bị hỏng encoding hoặc lưu sai font.
- Thử quy trình:

1) Dùng Word/LibreOffice mở file DOCX.
2) `Lưu As` => `Word Document (*.docx)` (đè ghi).
3) Xóa dữ liệu cũ của file đó trong DB:
   ```powershell
   Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest" `
     -ContentType "application/json" -Body (@{ paths=@("ten_file.docx") } | ConvertTo-Json)
   ```
4) Chạy lại ingest đúng file đó:
   ```powershell
   Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest" `
     -ContentType "application/json" -Body (@{ paths=@("ten_file.docx") } | ConvertTo-Json)
   ```

- Nếu vẫn sai, thử mở lại rồi `Lưu dưới dạng Unicode Text (*.txt)` một lần, đổi tên thành `.txt` và ingest file `.txt` trước.

Sau khi đã chuyển sang `.docx`, bạn có thể bỏ qua phần cài `antiword/catdoc`/`LibreOffice` nếu backend ingest ổn.

## 5) Dua data vao raw

Chi can copy file vao:

```powershell
backend/data/raw/
```

Nguoi dung da co 28 file trong raw trong folder nay (ban co the xem nhanh):

```powershell
Get-ChildItem -Name backend/data/raw
```

Luu y: nếu file la `.doc` (Word cũ), parser có thể cần công cụ chuyển đổi ngoài:
- `antiword` hoặc `catdoc`
- hoặc `LibreOffice` (`soffice`) có sẵn trên máy

Neu không có các công cụ này, convert thủ công `.doc` sang `.docx` hoặc `.pdf` rồi chép lại sẽ tốt hơn.

Sau khi chuyển xong, khuyên nên giữ nguyên tên file cũ và chỉ để lại `.docx`/`.pdf`/`.txt` trong `backend/data/raw/`.

## 6) Chay thu cong tung buoc

Mo 2 terminal:

Terminal 1 (run backend):

```powershell
cd "C:\Users\YOGA\OneDrive - Truong DH CNTT - University of Information Technology\Tai lieu\New project\backend"
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 (goi ingest):

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest" | ConvertTo-Json -Depth 4
```

Neu chi nap 1 vai file:

```powershell
$body = @{ paths = @("luat_hai_quan_54_2014_QH13.docx","thong_tu_121_2025_TT-BTC.pdf") } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest" -ContentType "application/json" -Body $body
```

Open frontend:
- http://127.0.0.1:8000/

Kiem tra nhanh:
- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/api/docs

## 7) Cac buoc kiem tra nhanh sau khi add file moi

1. Thay file trong backend/data/raw/
2. Ctrl + C tat server (neu can), chay lai run.ps1 hoac uvicorn
3. Goi lai /api/admin/ingest
4. test cau hoi tren giao dien

## 7.1) Sau khi chuyen .doc sang .docx: chay lai nhanh

Neu da chuyen va thay the file trong `backend/data/raw/`:

1) Chạy backend:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
cd "C:\Users\YOGA\OneDrive - Truong DH CNTT - University of Information Technology\Tai lieu\New project"
.\run.ps1
```

2) Hoặc nếu backend đang chạy:
```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest" | ConvertTo-Json -Depth 6
```

3) Chỉ ingest lại file bạn vừa đổi:
```powershell
$body = @{ paths = @("ten_file_moi.docx") } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest" -ContentType "application/json" -Body $body
```

4) Kiểm tra:
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/docs" -Method Get | ConvertTo-Json -Depth 6
```

## 8) Cau hinh moi truong

```powershell
$env:TOP_K = "7"
$env:SCORE_THRESHOLD = "1.5"
$env:SNIPPET_LENGTH = "240"
$env:SEARCH_INCLUDE_EXPIRED = "0" # 1 de lay luat da het hieu luc
$env:LEGAL_CHAT_PDF_DPI = "300"   # nang cao OCR cho scan kem
$env:LEGAL_CHAT_PDF_OCR_ENABLED = "1" # 0 de bo qua OCR neu can nhanh
$env:LEGAL_CHAT_OCR_MAX_PAGES = "0"   # 0 = xu ly het, hoac dat gioi han so trang neu file quang (vd: 8)
$env:LEGAL_CHAT_PDF_THREADS = "1"      # so luong thread chuyen doi pdf -> anh
```

### Giai quyet truong hop ingest dung o file PDF scan

Nếu ingest treo ở 1 file PDF (như `121_2025_TT-BTC_3_633118.pdf`), hay chạy từng bước:

1) Bỏ OCR để kiểm tra xem file có text gốc không:
```powershell
$env:LEGAL_CHAT_PDF_OCR_ENABLED = "0"
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest"
```

2) Nếu file là scan, bật OCR nhưng giảm độ nặng:
```powershell
$env:LEGAL_CHAT_PDF_OCR_ENABLED = "1"
$env:LEGAL_CHAT_PDF_DPI = "150"
$env:LEGAL_CHAT_OCR_MAX_PAGES = "12"
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest"
```

3) Ưu tiên ingest file đó trước hoặc riêng:
```powershell
$body = @{ paths = @("121_2025_TT-BTC_3_633118.pdf") } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/admin/ingest" -ContentType "application/json" -Body $body
```

## 9) Mô tả công nghệ, lý do lựa chọn (chuẩn ứng viên ứng tuyển)

### 9.1. Tổng quan kiến trúc
Hệ thống gồm 3 tầng cơ bản:

1. Tầng dữ liệu (Data Ingestion)
   - Nguồn gốc: các file pháp luật trong `backend/data/raw/` (docx, doc, pdf, txt).
   - Xử lý tiền đề:
     - Trích xuất text theo kiểu file.
     - Tách thành cấu trúc điều/khoản.
     - Lưu vào cơ sở dữ liệu SQLite.

2. Tầng nghiệp vụ/API
   - Backend cung cấp REST API bằng `FastAPI`.
   - Các endpoint chính:
     - `GET /health`
     - `POST /api/admin/ingest` (đọc lại dữ liệu)
     - `POST /api/chat` (hỏi đáp RAG)
     - `GET /api/docs`, `GET /api/docs/{doc_code}`, `GET /api/history/{session_id}`

3. Tầng trình bày (UI)
   - Giao diện web tĩnh (HTML/CSS/JS) tại `frontend/`.
   - Gửi câu hỏi, hiển thị đáp án + nguồn trích dẫn + trạng thái hiệu lực.

### 9.2. Công nghệ đã dùng và lý do chọn

- `FastAPI` (Backend)
  - Được chọn vì nhẹ, khởi động nhanh, rõ ràng, tài liệu API tự sinh, phù hợp làm prototype trong thời gian ngắn.
  - Hỗ trợ typing tốt, giúp code API minh bạch, ít lỗi runtime.
  - Dễ đóng gói với `uvicorn`.

- `SQLite`
  - Được chọn vì đơn giản, không cần cài server DB riêng.
  - Phù hợp yêu cầu "nhẹ, nhanh, không tốn chi phí", chạy được ngay trên máy cá nhân.
  - Dữ liệu vừa phải (vài chục/ vài trăm văn bản pháp lý) nên tối ưu hóa được tốt.

- `Python-docx`, `pypdf`
  - Dùng để đọc `.docx` và `.pdf` text mà không cần dịch vụ đám mây.
  - Đảm bảo khả năng chạy offline.

- `LibreOffice (soffice)` + `antiword/catdoc` (nếu có `.doc`)
  - Chọn theo hướng fallback miễn phí:
    - `LibreOffice` chuyển `.doc` sang text ổn cho đa số file.
    - `antiword/catdoc` là dự phòng nhẹ hơn.
  - Đây là cách giảm phụ thuộc vào OCR/đọc `.doc` thất thường.

- `Tesseract + pdf2image + Pillow` (chỉ khi PDF scan)
  - Chỉ kích hoạt khi PDF scan không tách chữ nổi bật.
  - Luôn để dạng optional dependency để hệ thống vẫn chạy được với dữ liệu text.

- Retrieval tự nhiên không AI/embedding
  - Mã tìm kiếm hiện tại dùng xếp hạng từ khóa + normalized text.
  - Lý do chọn:
    - Không tốn chi phí API AI.
    - Trả lời được ổn nếu dữ liệu đã tách điều/khoản tốt.
    - Tốc độ tra cứu nhanh cho quy mô đề tài (không cần vector DB phức tạp).

- Frontend HTML/CSS/JavaScript thuần
  - Dễ kiểm soát, nhẹ, không phụ thuộc framework lớn.
  - Triển khai nhanh, phù hợp mục tiêu 2 giờ làm đề mở.
  - Đảm bảo chạy trực tiếp bằng static files, không cần build pipeline.

- `uvicorn`
  - ASGI server nhẹ, phù hợp chạy local/API nhanh.

### 9.3. Lý do loại công nghệ này cho bài này (đề MỞ)

Mục tiêu của bài là giao nhanh, chạy ổn trong môi trường local và dễ demo:

- Ưu tiên miễn phí toàn bộ: chọn công nghệ mã nguồn mở/miễn phí, không ràng buộc cloud fee.
- Ưu tiên nhanh triển khai: giảm số thành phần hạ tầng cần vận hành.
- Dễ thuyết minh: kiến trúc đơn giản, đường đi dữ liệu rõ (ingest -> parse -> search -> answer -> citations).
- Dễ phòng sạch khi thuyết trình: khi hỏi sâu có thể giải thích chi tiết từng lớp và điểm giới hạn.

### 9.4. Các điểm giới hạn và hướng mở rộng

- Giới hạn hiện tại:
  - Trình tách điều/khoản dựa trên quy tắc text, phụ thuộc chất lượng text trích xuất.
  - Trường hợp văn bản scan quá nhiễu vẫn có thể nhận diện chưa đủ.
  - Ranking hiện tại chưa dùng embedding/LLM rerank.

- Hướng phát triển:
  - Thêm normalization nâng cao cho tên điều/khoản/lý do thay thế hiệu lực.
  - Thêm embedding + vector store (FAISS/pgvector) để tăng độ bao phủ semantic.
  - Kết hợp LLM (offline hoặc API rẻ hơn) chỉ cho bước tóm tắt/soạn ngôn ngữ.
  - Bổ sung luồng cập nhật phiên bản theo hiệu lực: thay thế/chồng chéo quy phạm pháp lý theo thời điểm.
