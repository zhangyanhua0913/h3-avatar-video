# One-click setup for h3-avatar-video on Windows.
# Checks Python / ffmpeg / 92K CLI, installs the CLI if missing, then runs the self-check.
# English-only output on purpose: PowerShell 5.1 mis-decodes UTF-8 without BOM.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-windows.ps1
#   ... -SkipCli   skip CLI install, only check
param([switch]$SkipCli)

$ErrorActionPreference = "Continue"
$skillRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$cliPath = Join-Path $env:LOCALAPPDATA "92k\bin\92k.exe"
$fail = 0

function Line($msg) { Write-Host $msg }
function Ok($msg)   { Write-Host "[OK]   $msg" -ForegroundColor Green }
function Bad($msg)  { Write-Host "[FAIL] $msg" -ForegroundColor Red }
function Info($msg) { Write-Host "[..]   $msg" -ForegroundColor Cyan }

Line "=== h3-avatar-video setup (Windows) ==="

# 1. Python
Info "checking python..."
$python = $null
foreach ($c in @("python", "py")) {
    $p = Get-Command $c -ErrorAction SilentlyContinue
    if ($p) {
        $v = & $c --version 2>&1
        if ($v -match "3\.(\d+)") {
            if ([int]$Matches[1] -ge 9) { $python = $c; Ok "python: $v ($c)"; break }
        }
    }
}
if (-not $python) {
    Bad "Python 3.9+ not found"
    Line "    install from https://www.python.org/downloads/  (check 'Add python.exe to PATH')"
    $fail++
}

# 2. ffmpeg
Info "checking ffmpeg..."
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
$fp = Get-Command ffprobe -ErrorAction SilentlyContinue
if ($ff -and $fp) {
    Ok "ffmpeg + ffprobe found"
} else {
    Bad "ffmpeg / ffprobe missing"
    Line "    run: winget install Gyan.FFmpeg"
    Line "    then close and reopen the terminal"
    $fail++
}

# 3. 92K CLI
Info "checking 92k CLI..."
$cli = $null
if ($env:N92K_CLI -and (Test-Path $env:N92K_CLI)) { $cli = $env:N92K_CLI }
elseif (Test-Path $cliPath) { $cli = $cliPath }
else {
    $found = Get-Command 92k -ErrorAction SilentlyContinue
    if ($found) { $cli = $found.Source }
}

if (-not $cli) {
    if ($SkipCli) {
        Bad "92k CLI not installed (skipped)"
        $fail++
    } else {
        Info "92k CLI not installed, fetching official installer..."
        $dir = Join-Path $env:TEMP ("92k-setup-" + [Guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir | Out-Null
        $inst = Join-Path $dir "install.ps1"
        try {
            Invoke-WebRequest "https://api8.92k.fun/api/agent/v1/install.ps1" -OutFile $inst
            Line "    downloaded: $inst"
            Line "    (this is the official script from api8.92k.fun; read it before you trust it)"
            powershell -NoProfile -ExecutionPolicy Bypass -File $inst
            if (Test-Path $cliPath) { $cli = $cliPath; Ok "92k CLI installed: $cliPath" }
            else { Bad "installer finished but CLI not found at $cliPath"; $fail++ }
        } catch {
            Bad "failed to install 92k CLI: $_"
            Line "    read https://api8.92k.fun/api/agent/v1/install.md and install manually"
            $fail++
        }
    }
} else {
    $ver = & $cli --version 2>&1 | Out-String
    Ok "92k CLI: $cli"
    if ($ver -match '"version":"([\d.]+)"') {
        $v = $Matches[1]
        if ([int](($v -split "\.")[0]) -lt 1 -or ([int](($v -split "\.")[1]) -lt 9)) {
            Bad "version $v is older than 1.9"
            Line "    run: $cli --site cn update"
            $fail++
        } else { Ok "version $v" }
    }
}

# 4. login
if ($cli) {
    Info "checking token / login..."
    $st = & $cli --site cn auth status 2>&1 | Out-String
    if ($st -match '"authenticated":true') {
        Ok "already logged in"
    } else {
        Line ""
        Line "    Not logged in yet. Two steps:"
        Line "      1) open https://92k.fun/225 and create a token (copy it once)"
        Line "      2) run this in YOUR OWN terminal, paste the token when asked (hidden input):"
        Line "           `"$cli`" --site cn auth login"
        Line "    Never paste the token into chat, screenshots or config files."
        Line "    After login, re-run this script."
        $fail++
    }
}

# 5. self-check
if ($python -and $fail -eq 0) {
    Line ""
    Info "running self-check..."
    & $python (Join-Path $skillRoot "scripts\setup.py")
}

Line ""
if ($fail -eq 0) {
    Line "All set. Next:"
    Line "  $python scripts/init.py --project-dir D:\talk --photo D:\me.jpg"
} else {
    Line "$fail item(s) need fixing, see messages above."
}
