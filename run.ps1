param(
  [switch]$SkipInstall = $false,
  [switch]$WithOcr = $false,
  [string]$ListenHost = "127.0.0.1",
  [int]$Port = 8000
)

$outputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $outputEncoding
$OutputEncoding = $outputEncoding
[Console]::InputEncoding = $outputEncoding
chcp 65001 | Out-Null

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $root "backend"
$venvDir = Join-Path $backendDir ".venv"
$dataRawDir = Join-Path $backendDir "data\raw"

function Resolve-PythonCmd {
  if (Get-Command py -ErrorAction SilentlyContinue) { return "py" }
  if (Get-Command python -ErrorAction SilentlyContinue) { return "python" }
  throw "Khong tim thay python/py tren PATH. Vui long cai Python hoac chay bang cmd ho tro Python."
}

if (-not (Test-Path $backendDir)) {
  throw "Khong tim thay thu muc backend: $backendDir"
}
if (-not (Test-Path $dataRawDir)) {
  New-Item -ItemType Directory -Path $dataRawDir | Out-Null
}

$pythonCmd = Resolve-PythonCmd
$venvPython = Join-Path $venvDir "Scripts\python.exe"

if (-not (Test-Path $venvDir)) {
  Write-Host "Tao moi moi truong .venv..."
  if ($pythonCmd -eq "py") {
    & $pythonCmd -3 -m venv $venvDir
  } else {
    & $pythonCmd -m venv $venvDir
  }
}
if (-not (Test-Path $venvPython)) {
  throw "Tao .venv that bai. Vui long kiem tra Python."
}

if (-not $SkipInstall) {
  Write-Host "Cai dependencies chinh..."
  & $venvPython -m pip install -r "$backendDir\requirements.txt"
  if ($WithOcr) {
    Write-Host "Cai dependencies OCR..."
    & $venvPython -m pip install -r "$backendDir\requirements-ocr.txt"
    Write-Host "Luu y: can cai Tesseract OCR + Poppler tren may."
  }
}

Write-Host "Khoi dong backend (port $Port)..."
$uvicornArgs = @("-m","uvicorn","app.main:app","--reload","--host",$ListenHost,"--port",$Port)
$serverProc = Start-Process -FilePath $venvPython -ArgumentList $uvicornArgs -WorkingDirectory $backendDir -PassThru

$baseUrl = "http://$ListenHost`:$Port"
$ok = $false
for ($i = 0; $i -lt 30; $i++) {
  try {
    Invoke-RestMethod "$baseUrl/health" -Method Get -TimeoutSec 2 | Out-Null
    $ok = $true
    break
  } catch {
    Start-Sleep -Seconds 1
  }
}

if (-not $ok) {
  Write-Warning "Backend chua san sang. Kiem tra lai cong $Port hoac log loi."
  Write-Host "Dung process:  $($serverProc.Id)"
  exit 1
}

Write-Host "Dang ingest tat ca file trong data/raw..."
try {
  $report = Invoke-RestMethod -Method Post "$baseUrl/api/admin/ingest"
  Write-Host "Ingest xong. Tong: $($report.total) | Thanh cong: $($report.success) | Loi: $($report.failed)"
  if ($report.items) {
    foreach ($item in $report.items) {
      if ($item.status -eq "ok") {
        $result = $item.result
        $docCode = $result.doc_code
        $sections = $result.sections
        Write-Host "[OK] $($item.file) | code=$docCode | sections=$sections"
      } else {
        Write-Host "[ER] $($item.file) | $($item.error)"
      }
    }
  } else {
    Write-Host "Khong co ket qua tra ve."
  }
  Write-Host "Ingest thanh cong."
} catch {
  Write-Warning "Ingest loi. Ban co the chay lai thu cong bang: Invoke-RestMethod -Method Post `"$baseUrl/api/admin/ingest`""
}

Write-Host ""
Write-Host "Dang chay: $baseUrl"
Write-Host "Mo giao dien: $baseUrl/"
Write-Host "Dung server bang: taskkill /PID $($serverProc.Id) /F"
Write-Host "An Enter de ket thuc script."
[void](Read-Host)
