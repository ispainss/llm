param([switch]$Check)

$ErrorActionPreference = 'Stop'
$backendDir = Join-Path $PSScriptRoot 'backend'
$frontendDir = Join-Path $PSScriptRoot 'frontend'
$python = Join-Path $backendDir '.venv\Scripts\python.exe'
$node = (Get-Command node.exe).Source
$ip = Get-NetIPAddress -InterfaceAlias 'WLAN' -AddressFamily IPv4 |
    Where-Object { $_.AddressState -eq 'Preferred' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object -First 1 -ExpandProperty IPAddress
if (-not $ip) { throw 'No usable IPv4 address found on WLAN.' }

foreach ($file in @($python, (Join-Path $PSScriptRoot '.env'), (Join-Path $frontendDir 'node_modules\vite\dist\node\index.js'))) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Required file not found: $file" }
}
$listeners = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
    Where-Object { $_.LocalPort -in 5173, 8000 }
if ($listeners) {
    $listeners | Format-Table LocalAddress, LocalPort, OwningProcess -AutoSize | Out-Host
    throw 'TCP port 5173 or 8000 is in use. Stop the other project instance and retry.'
}

$vite = @'
import { createServer } from 'vite'
process.env.VITE_API_BASE_URL = '/api-proxy'
const host = process.argv[1]
const server = await createServer({ server: {
  host, port: 5173, strictPort: true, fs: { allow: [process.cwd()] },
  proxy: { '/api-proxy/api/': {
    target: 'http://127.0.0.1:8000',
    rewrite: path => path.slice('/api-proxy'.length)
  } }
} })
try {
  await server.listen()
  const url = 'http://' + host + ':5173'
  if (process.argv[2] === 'check') {
    const page = await fetch(url + '/')
    const api = await fetch(url + '/api-proxy/api/health')
    const body = await api.text()
    console.log('PAGE HTTP ' + page.status)
    console.log('API HTTP ' + api.status + ' ' + body)
    if (!page.ok || !api.ok || JSON.parse(body).database !== 'connected') process.exitCode = 1
  } else {
    console.log('Open on your phone: ' + url + '/')
    console.log('Keep this terminal open. Press Ctrl+C to stop.')
  }
} finally {
  if (process.argv[2] === 'check') await server.close()
}
'@

$backend = $null
$mode = if ($Check) { 'check' } else { 'serve' }
Push-Location -LiteralPath $frontendDir
try {
    $backend = Start-Process -FilePath $python -WorkingDirectory $backendDir -ArgumentList '-m uvicorn app.main:app --env-file ..\.env --host 127.0.0.1 --port 8000' -WindowStyle Hidden -PassThru
    $ready = $false
    for ($i = 0; $i -lt 40 -and -not $backend.HasExited; $i++) {
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 2
            if ($health.status -eq 'ok' -and $health.database -eq 'connected') { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 250 }
    }
    if (-not $ready) { throw 'Backend health check failed. Verify MySQL and ddl\.env.' }
    & $node --input-type=module -e $vite -- $ip $mode
    if ($LASTEXITCODE -ne 0) { throw "Vite exited with code $LASTEXITCODE." }
} finally {
    if ($backend -and -not $backend.HasExited) {
        & taskkill.exe /PID $backend.Id /T /F | Out-Null
    }
    Pop-Location
}
