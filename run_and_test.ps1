# Run uvicorn and the smoke test in a single process group so the server
# stays alive for the duration of the test.

$env:MOCK_SSH = "1"
$proj = "D:\Puko\b2b_troubleshoot"
$py   = "D:\Puko\.venv\Scripts\python.exe"

Write-Host "[*] starting uvicorn..." -ForegroundColor Cyan
$proc = Start-Process -FilePath $py `
    -ArgumentList @("-m","uvicorn","app:app","--host","127.0.0.1","--port","8000","--app-dir",$proj) `
    -WorkingDirectory $proj `
    -PassThru `
    -RedirectStandardOutput "$proj\uvi.out" `
    -RedirectStandardError  "$proj\uvi.err"
Write-Host "[*] uvicorn pid=$($proc.Id)"

# wait for port
$ok = $false
for ($i=0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $client.Connect("127.0.0.1", 8000)
        $client.Close()
        $ok = $true
        break
    } catch { }
}
if (-not $ok) {
    Write-Host "[!] uvicorn didn't open the port" -ForegroundColor Red
    Get-Content "$proj\uvi.err" -ErrorAction SilentlyContinue
    exit 1
}
Write-Host "[*] port open, running smoke test" -ForegroundColor Cyan

& $py "$proj\test_api.py"

Write-Host "[*] stopping uvicorn..." -ForegroundColor Cyan
Stop-Process -Id $proc.Id -Force
Write-Host "[*] done" -ForegroundColor Green
