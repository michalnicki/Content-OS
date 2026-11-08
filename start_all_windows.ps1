$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Quote = [char]34

function Read-DotEnv([string]$Path) {
    $map = @{}
    if (-not (Test-Path $Path)) { return $map }
    foreach ($line in Get-Content -LiteralPath $Path) {
        $trim = $line.Trim()
        if (-not $trim -or $trim.StartsWith("#")) { continue }
        $idx = $trim.IndexOf("=")
        if ($idx -lt 1) { continue }
        $key = $trim.Substring(0, $idx).Trim()
        $value = $trim.Substring($idx + 1).Trim()
        if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        $map[$key] = $value
    }
    return $map
}

$DotEnv = Read-DotEnv (Join-Path $Root ".env")

function Get-Config([string]$Name, [string]$Default = "") {
    $processValue = [Environment]::GetEnvironmentVariable($Name, "Process")
    if ($processValue) { return $processValue }
    if ($DotEnv.ContainsKey($Name) -and $DotEnv[$Name]) { return [string]$DotEnv[$Name] }
    return $Default
}

function Test-Endpoint([string]$Url) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
        return ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500)
    } catch {
        return $false
    }
}

function Wait-Endpoint([string]$Name, [string]$Url, [int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-Endpoint $Url) {
            Write-Host "[OK] $Name odpowiada: $Url" -ForegroundColor Green
            return
        }
        Start-Sleep -Seconds 2
    }
    throw "$Name nie wystartowal w ciagu $TimeoutSeconds s. Sprawdz jego okno/logi. Oczekiwany endpoint: $Url"
}

function Start-CmdWindow([string]$Title, [string]$Command, [string]$WorkingDirectory) {
    Write-Host "[START] $Title" -ForegroundColor Cyan
    Start-Process -FilePath "cmd.exe" -ArgumentList @("/k", "title $Title && $Command") -WorkingDirectory $WorkingDirectory | Out-Null
}

Write-Host ""
Write-Host "=========================================="
Write-Host "       Content OS - start wszystkiego"
Write-Host "=========================================="
Write-Host ""

if (-not (Test-Path (Join-Path $Root ".venv\Scripts\python.exe"))) {
    throw "Brak .venv. Najpierw uruchom setup_windows.bat."
}

# One-click mode owns the local LM lifecycle for this Content OS process.
# The app loads only the model needed by the current AI stage and can release
# it before manual ComfyUI generation.
$env:CONTENT_OS_LMSTUDIO_MODEL_MANAGEMENT = "true"

$PlannerBase = (Get-Config "CONTENT_OS_PLANNER_BASE_URL" "http://127.0.0.1:1234/v1").TrimEnd("/")
$LmHealth = "$PlannerBase/models"

if (Test-Endpoint $LmHealth) {
    Write-Host "[OK] LM Studio juz dziala." -ForegroundColor Green
} else {
    $LmCommand = Get-Config "CONTENT_OS_LMSTUDIO_START_CMD" ""
    if ($LmCommand) {
        Start-CmdWindow "LM Studio server" $LmCommand $Root
    } else {
        $lms = Get-Command "lms" -ErrorAction SilentlyContinue
        if (-not $lms) {
            $candidate = Join-Path $env:USERPROFILE ".lmstudio\bin\lms.exe"
            if (Test-Path $candidate) {
                $lms = Get-Item $candidate
            }
        }
        if (-not $lms) {
            throw "Nie znaleziono CLI LM Studio 'lms'. Uruchom LM Studio przynajmniej raz albo ustaw CONTENT_OS_LMSTUDIO_START_CMD w .env."
        }
        Write-Host "[START] LM Studio server przez lms server start" -ForegroundColor Cyan
        Start-Process -FilePath $lms.Source -ArgumentList @("server", "start") -WindowStyle Hidden | Out-Null
    }
    Wait-Endpoint "LM Studio" $LmHealth 90
}

$ComfyBase = (Get-Config "COMFYUI_URL" "http://127.0.0.1:8188").TrimEnd("/")
$ComfyHealth = "$ComfyBase/system_stats"

if (Test-Endpoint $ComfyHealth) {
    Write-Host "[OK] ComfyUI juz dziala." -ForegroundColor Green
} else {
    $ComfyCommand = Get-Config "CONTENT_OS_COMFYUI_START_CMD" ""
    $ComfyWorkingDir = $Root

    if (-not $ComfyCommand) {
        $configuredRoot = Get-Config "CONTENT_OS_COMFYUI_ROOT" ""
        $candidates = @(
            $configuredRoot,
            (Join-Path $env:USERPROFILE "ComfyUI_windows_portable"),
            (Join-Path $env:USERPROFILE "Desktop\ComfyUI_windows_portable"),
            (Join-Path $env:USERPROFILE "Downloads\ComfyUI_windows_portable"),
            "C:\ComfyUI_windows_portable"
        ) | Where-Object { $_ } | Select-Object -Unique

        foreach ($candidateRoot in $candidates) {
            if (-not (Test-Path $candidateRoot)) { continue }
            $gpuBat = Join-Path $candidateRoot "run_nvidia_gpu.bat"
            if (Test-Path $gpuBat) {
                $ComfyWorkingDir = $candidateRoot
                $ComfyCommand = "call $Quote$gpuBat$Quote"
                break
            }

            $embeddedPython = Join-Path $candidateRoot "python_embeded\python.exe"
            $mainPy = Join-Path $candidateRoot "ComfyUI\main.py"
            if ((Test-Path $embeddedPython) -and (Test-Path $mainPy)) {
                $ComfyWorkingDir = $candidateRoot
                $ComfyCommand = "$Quote$embeddedPython$Quote -s $Quote$mainPy$Quote --windows-standalone-build"
                break
            }
        }
    }

    if (-not $ComfyCommand) {
        throw "Nie znaleziono lokalnej instalacji ComfyUI. Ustaw w .env CONTENT_OS_COMFYUI_ROOT=C:\sciezka\do\ComfyUI_windows_portable albo CONTENT_OS_COMFYUI_START_CMD=<komenda startowa>."
    }

    Start-CmdWindow "ComfyUI" $ComfyCommand $ComfyWorkingDir
    Wait-Endpoint "ComfyUI" $ComfyHealth 180
}

$ContentUrl = "http://127.0.0.1:8000"
$ContentHealth = "$ContentUrl/api/health"

if (Test-Endpoint $ContentHealth) {
    Write-Host "[OK] Content OS juz dziala." -ForegroundColor Green
    Start-Process $ContentUrl | Out-Null
    Write-Host ""
    Write-Host "Wszystko gotowe." -ForegroundColor Green
    exit 0
}

Write-Host "[START] Content OS" -ForegroundColor Cyan
$startBat = Join-Path $Root "start_windows.bat"
Start-Process -FilePath "cmd.exe" -ArgumentList @("/k", "call $Quote$startBat$Quote") -WorkingDirectory $Root | Out-Null
Wait-Endpoint "Content OS" $ContentHealth 60

Write-Host ""
Write-Host "=========================================="
Write-Host "  GOTOWE: LM Studio + ComfyUI + Content OS"
Write-Host "=========================================="
Write-Host ""
