$Root = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location -LiteralPath $Root
 
Write-Host "Starting Backend (127.0.0.1:8002) and Frontend (127.0.0.1:5174) in this terminal..." -ForegroundColor Cyan
Write-Host "Press Ctrl+C to stop both servers.`n" -ForegroundColor Yellow
 
$backendJob = Start-Job -Name "SmartSearchBackend" -ScriptBlock {
    param($dir)
    Set-Location -LiteralPath $dir
    & "$dir\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload 2>&1
} -ArgumentList $Root
 
$frontendJob = Start-Job -Name "SmartSearchFrontend" -ScriptBlock {
    param($dir)
    Set-Location -LiteralPath "$dir\frontend"
    npm.cmd run dev 2>&1
} -ArgumentList $Root
 
try {
    while ($backendJob.State -eq 'Running' -or $frontendJob.State -eq 'Running') {
        Receive-Job -Job $backendJob -ErrorAction SilentlyContinue | ForEach-Object {
            Write-Host "[BACKEND]  $_" -ForegroundColor Green
        }
        Receive-Job -Job $frontendJob -ErrorAction SilentlyContinue | ForEach-Object {
            Write-Host "[FRONTEND] $_" -ForegroundColor Cyan
        }
        Start-Sleep -Milliseconds 250
    }
}
finally {
    Write-Host "`nStopping Backend and Frontend servers..." -ForegroundColor Yellow
    Stop-Job -Job $backendJob, $frontendJob -ErrorAction SilentlyContinue
    Remove-Job -Job $backendJob, $frontendJob -Force -ErrorAction SilentlyContinue
    foreach ($port in @(8002, 5174)) {
        Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    }
}
