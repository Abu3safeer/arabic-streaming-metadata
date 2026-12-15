# Arabic streaming metadata - Windows installer / updater (per user, no admin needed).
# One line, in PowerShell:
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/Abu3safeer/arabic-streaming-metadata/main/windows/install.ps1)))
# Or double-click windows\install.bat inside an existing copy. Safe to run again (it updates instead of reinstalling).
param(
    [string]$Dir = "$env:USERPROFILE\arabic-streaming-metadata",
    [string]$Time = "04:00",        # daily run time (local clock)
    [switch]$NoTask,                # do not create the scheduled task
    [switch]$RunNow                 # start a full cycle right after installing
)
$ErrorActionPreference = "Continue"
$Repo = "https://github.com/Abu3safeer/arabic-streaming-metadata.git"
$TaskName = "ArabicStreamingMetadata"
function Say($m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

function Find-Python {
    foreach ($v in "313", "312", "311", "310") {
        $p = "$env:LOCALAPPDATA\Programs\Python\Python$v\python.exe"
        if (Test-Path $p) { return $p }
    }
    foreach ($c in "py.exe", "python.exe") {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if (-not $cmd -or $cmd.Source -match "WindowsApps") { continue }
        $a = @("-c", "import sys;print(sys.executable)"); if ($c -eq "py.exe") { $a = @("-3") + $a }
        $x = & $cmd.Source @a 2>$null
        if ($LASTEXITCODE -eq 0 -and $x -and "$x" -notmatch "WindowsApps") { return "$x".Trim() }
    }
    return $null
}

function Find-Git {
    $g = Get-Command git.exe -ErrorAction SilentlyContinue
    if ($g) { return $g.Source }
    $x86 = [Environment]::GetFolderPath("ProgramFilesX86")
    foreach ($p in "$env:ProgramFiles\Git\cmd\git.exe", "$x86\Git\cmd\git.exe", "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe") {
        if (Test-Path $p) { return $p }
    }
    return $null
}

# ---- Python (per user)
$py = Find-Python
if (-not $py) {
    Say "Installing Python 3.12 for this user (no admin)"
    $wg = Get-Command winget.exe -ErrorAction SilentlyContinue
    if ($wg) {
        & $wg.Source install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host
        $py = Find-Python
    }
    if (-not $py) {
        $exe = Join-Path $env:TEMP "python-3.12.10-amd64.exe"
        Invoke-WebRequest -UseBasicParsing "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" -OutFile $exe
        Start-Process -Wait -FilePath $exe -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_test=0", "Include_launcher=0", "Shortcuts=0"
        $py = Find-Python
    }
    if (-not $py) { Fail "Python could not be installed. Install Python 3.12 from python.org (Install for me only), then run this again." }
}
Say "Python: $py"

# ---- Git
$git = Find-Git
if (-not $git) {
    Say "Installing Git for this user"
    $wg = Get-Command winget.exe -ErrorAction SilentlyContinue
    if ($wg) { & $wg.Source install -e --id Git.Git --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host }
    $git = Find-Git
    if (-not $git) { Fail "Git is missing. Install Git for Windows from git-scm.com, then run this again." }
}
Say "Git: $git"

# ---- Code + data
if (Test-Path (Join-Path $Dir ".git")) {
    Say "Updating $Dir"
    & $git -C $Dir pull --no-edit origin main 2>&1 | Out-Host
} else {
    Say "Downloading the repository to $Dir (first time takes a few minutes)"
    & $git clone --filter=blob:none $Repo $Dir 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) { Fail "git clone failed" }
}
& $git -C $Dir config core.longpaths true

# ---- Virtual environment + packages
$venvPy = Join-Path $Dir ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    Say "Creating .venv"
    & $py -m venv (Join-Path $Dir ".venv")
    if (-not (Test-Path $venvPy)) { Fail "could not create the virtual environment" }
}
Say "Installing Python packages"
& $venvPy -m pip install -q --disable-pip-version-check -r (Join-Path $Dir "requirements.txt") 2>&1 | Out-Host
if ($LASTEXITCODE -ne 0) { Fail "pip install failed" }

# ---- Push access check (needs a one-time GitHub sign-in on this PC)
$env:GIT_TERMINAL_PROMPT = "0"; $env:GCM_INTERACTIVE = "never"
& $git -C $Dir push --dry-run origin HEAD:main *> $null
$canPush = ($LASTEXITCODE -eq 0)
Remove-Item Env:GCM_INTERACTIVE -ErrorAction SilentlyContinue
if ($canPush) { Say "GitHub push access: OK" } else {
    Write-Host "GitHub push access: NOT YET. Double-click windows\signin.bat once and sign in to GitHub in the browser window." -ForegroundColor Yellow
}

# ---- Daily scheduled task (current user, no admin)
if (-not $NoTask) {
    $pyw = Join-Path $Dir ".venv\Scripts\pythonw.exe"
    $user = "$env:USERDOMAIN\$env:USERNAME"
    $act = New-ScheduledTaskAction -Execute $pyw -Argument ('"' + (Join-Path $Dir "windows\cycle.py") + '" --skip-if-recent-hours 1') -WorkingDirectory $Dir
    $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Hours 8) -MultipleInstances IgnoreNew
    $pr = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $daily = New-ScheduledTaskTrigger -Daily -At $Time
    try {
        $logon = New-ScheduledTaskTrigger -AtLogOn -User $user
        Register-ScheduledTask -TaskName $TaskName -Action $act -Trigger @($daily, $logon) -Settings $set -Principal $pr -Force -ErrorAction Stop | Out-Null
        Say "Scheduled task '$TaskName': daily at $Time + at sign-in (skipped if a run finished in the last hour)"
    } catch {
        try {
            Register-ScheduledTask -TaskName $TaskName -Action $act -Trigger $daily -Settings $set -Principal $pr -Force -ErrorAction Stop | Out-Null
            Say "Scheduled task '$TaskName': daily at $Time (runs later if the PC was off)"
        } catch { Write-Host "Could not create the scheduled task: $_" -ForegroundColor Yellow }
    }
}

Say "Done. Run now: windows\run.bat   Status page: windows\status.bat"
if ($RunNow) { Start-Process -FilePath (Join-Path $Dir ".venv\Scripts\pythonw.exe") -ArgumentList ('"' + (Join-Path $Dir "windows\cycle.py") + '"') -WorkingDirectory $Dir }
