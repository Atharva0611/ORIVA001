$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$py = "C:\final year project\AI-POLLUTION-SYSTEM\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "$root\.venv\Scripts\python.exe" }
if (-not (Test-Path $py)) { $py = "python" }

foreach ($port in @(8086, 5185)) {
    Get-NetTCPConnection -LocalPort $port -State Listen | ForEach-Object {
        Stop-Process -Id $_.OwningProcess -Force
    }
}
Start-Sleep -Seconds 1

Start-Process -FilePath $py -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8086" -WorkingDirectory $root -WindowStyle Minimized
Start-Process -FilePath $py -ArgumentList "-m", "http.server", "5185", "--bind", "127.0.0.1", "--directory", "frontend" -WorkingDirectory $root -WindowStyle Minimized

Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:5185/?v=$(Get-Random)"