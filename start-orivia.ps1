$root = "C:\final year project\ORIVIA OO1"
Set-Location $root

# 1. Clean ports 8086 and 5179
foreach ($port in 8086, 5179) {
    $pids = (Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue).OwningProcess | Select-Object -Unique
    foreach ($p in $pids) { if ($p -gt 0) { taskkill /F /T /PID $p 2>$null | Out-Null } }
}

# 2. Locate venv Python and Vite frontend folder
$py = (Get-ChildItem -Path $root -Recurse -Depth 2 -Filter "python.exe" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match "Scripts\\python\.exe" } | Select-Object -First 1).FullName
if (-not $py) { $py = "python" }

$mod = if (Test-Path ".\backend\main.py") { "backend.main:app" } else { "backend.orivia_backend:app" }
$vite = Get-ChildItem -Path $root -Recurse -Depth 2 -Filter "vite.config.*" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch "node_modules" } | Select-Object -First 1
$feDir = if ($vite) { $vite.DirectoryName } else { $root }

# 3. Start Backend (:8086) and Frontend (:5179)
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root'; & '$py' -m uvicorn $mod --host 127.0.0.1 --port 8086 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$feDir'; npx vite --host 127.0.0.1 --port 5179"

# 4. Wait for backend health and open dashboard
for ($i = 0; $i -lt 10; $i++) {
    Start-Sleep -Seconds 1
    try {
        $h = Invoke-RestMethod "http://127.0.0.1:8086/api/health"
        Write-Host "ORIVIA Backend ONLINE -> $($h.status)" -ForegroundColor Green
        break
    } catch {}
}
Start-Process "http://127.0.0.1:5179"