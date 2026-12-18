$root = "C:\final year project\ORIVIA OO1"
$snapDir = "C:\final year project\ORIVIA OO1\.orivia_snapshots\snap_20261207_001642"
Get-ChildItem -Path $snapDir -Recurse -File | Where-Object { $_.FullName -ne $PSCommandPath } | ForEach-Object {
    $rel = $_.FullName.Substring($snapDir.Length).TrimStart("\", "/")
    $target = Join-Path $root $rel
    New-Item -ItemType Directory -Force -Path (Split-Path $target -Parent) | Out-Null
    Copy-Item $_.FullName $target -Force
    Write-Host "Restored: $rel" -ForegroundColor Yellow
}