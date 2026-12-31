[CmdletBinding()]
param([ValidateRange(0,65535)][int]$Port = 8765)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = $null
    foreach ($name in @('.\.venv\Scripts\python.exe', 'python.exe', 'py.exe')) {
        $cmd = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($cmd -and $cmd.Source -notlike '*\Microsoft\WindowsApps\python.exe') {
            & $cmd.Source -B -c 'import sys; sys.exit(sys.version_info < (3,11))'
            if ($LASTEXITCODE -eq 0) { $python = $cmd.Source; break }
        }
    }
    if (!$python) { throw 'Install Python 3.11+ and add it to PATH.' }
    if (!(Test-Path -LiteralPath '.local\mind.sqlite')) {
        if (!(Test-Path -LiteralPath 'knowledge\datasets\concepts.jsonl')) {
            throw 'Missing knowledge/datasets. Restore the complete Graphics Mind checkout first.'
        }
        Write-Host 'Initializing Graphics Mind workspace...'
        & $python -B -m mind workspace init
        if ($LASTEXITCODE) { throw 'Workspace initialization failed.' }
    }

    if ($Port) {
        $version = (Get-Content knowledge\active.json -Raw -Encoding UTF8 | ConvertFrom-Json).active.version
        $listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
        $free = 0
        foreach ($candidate in $Port..([Math]::Min(65535, $Port + 9))) {
            if ($candidate -notin $listeners.Port) {
                if (!$free) { $free = $candidate }
                if ($candidate -ge $Port + 1) { break }
                continue
            }
            $url = "http://127.0.0.1:$candidate/"
            try { $catalog = Invoke-RestMethod ($url + 'api/catalog') -TimeoutSec 2 }
            catch { continue }
            if ($version -and $catalog.version -eq $version -and $catalog.ai -and $catalog.topics) {
                Write-Host "Graphics Mind  $url"
                Start-Process -FilePath $url
                return
            }
        }
        $Port = $free
    }

    Write-Host 'Starting Graphics Mind. Keep this window open. Press Ctrl+C to stop.'
    & $python -B -m mind web --port $Port | ForEach-Object {
        Write-Host $_
        if ($_ -match '^Graphics Mind\s+(http://127\.0\.0\.1:\d+/)$') {
            Start-Process -FilePath $Matches[1]
        }
    }
    if ($LASTEXITCODE) { throw 'Graphics Mind failed to start.' }
}
finally {
    Pop-Location
}
