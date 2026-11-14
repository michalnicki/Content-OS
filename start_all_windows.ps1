$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Quote = [char]34
. (Join-Path $Root "scripts\windows_runtime.ps1")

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

$LaunchConfig = Initialize-ContentOsNormalEnvironment $Root $DotEnv
$ContentUrl = "http://127.0.0.1:8000"
$ContentPort = 8000
$InitialContentProbe = Test-ContentOsRuntime $ContentUrl $LaunchConfig.WorkspaceId
$InitialContentOwner = Get-ContentOsPortOwner $ContentPort
if (($InitialContentOwner -or (Test-ContentOsHttpReachable $ContentUrl)) -and -not $InitialContentProbe.IsValid) {
    throw (Format-ContentOsPortConflict $ContentPort $InitialContentProbe.Reason $InitialContentOwner)
}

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

function Get-LmHeaders() {
    $headers = @{}
    $token = Get-Config "LM_STUDIO_API_TOKEN" ""
    if ($token) {
        $headers["Authorization"] = "Bearer $token"
    }
    return $headers
}

function Get-LmModels([string]$NativeBase) {
    try {
        $response = Invoke-RestMethod -Method Get -Uri "$NativeBase/api/v1/models" -Headers (Get-LmHeaders) -TimeoutSec 15
    } catch {
        throw "LM Studio odpowiada, ale nie udalo sie odczytac /api/v1/models. Content OS wymaga LM Studio 0.4+ z native REST API. Szczegoly: $($_.Exception.Message)"
    }
    if ($null -eq $response.models) {
        throw "LM Studio /api/v1/models zwrocil nieoczekiwany format odpowiedzi."
    }
    return @($response.models)
}

function Test-LmModelLoaded($Model, [string]$RequestedName) {
    if (-not $Model) { return $false }
    $key = [string]$Model.key
    foreach ($instance in @($Model.loaded_instances)) {
        $instanceId = [string]$instance.id
        if ($key -eq $RequestedName -or $instanceId -eq $RequestedName) {
            return $true
        }
    }
    return $false
}

function Set-DotEnvValue([string]$Path, [string]$Name, [string]$Value) {
    $lines = @()
    if (Test-Path $Path) {
        $lines = @(Get-Content -LiteralPath $Path)
    }

    $escapedName = [Regex]::Escape($Name)
    $replacement = "$Name=$Value"
    $updated = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$escapedName\s*=") {
            $lines[$i] = $replacement
            $updated = $true
            break
        }
    }

    if (-not $updated) {
        if ($lines.Count -gt 0 -and $lines[-1].Trim()) {
            $lines += ""
        }
        $lines += $replacement
    }

    Set-Content -LiteralPath $Path -Value $lines -Encoding UTF8

    # Keep the current launcher process in sync with the file we just wrote.
    # Otherwise later readiness stages can still read a stale value from the
    # startup snapshot even though .env is already corrected on disk.
    $script:DotEnv[$Name] = $Value
    [Environment]::SetEnvironmentVariable($Name, $Value, "Process")
}

function Ensure-PlannerModel([string]$NativeBase) {
    $models = @(Get-LmModels $NativeBase)
    $llms = @($models | Where-Object { [string]$_.type -eq "llm" })
    if ($llms.Count -eq 0) {
        throw "LM Studio nie ma zadnego dostepnego modelu LLM. Pobierz model w LM Studio i uruchom start_all ponownie."
    }

    $requested = (Get-Config "CONTENT_OS_PLANNER_MODEL" "").Trim()

    if (-not $requested) {
        $loadedLlms = @($llms | Where-Object { @($_.loaded_instances).Count -gt 0 })

        if ($loadedLlms.Count -eq 1) {
            $requested = [string]$loadedLlms[0].key
        } elseif ($loadedLlms.Count -eq 0 -and $llms.Count -eq 1) {
            $requested = [string]$llms[0].key
        } else {
            $choices = ($llms | ForEach-Object {
                $state = if (@($_.loaded_instances).Count -gt 0) { "loaded" } else { "available" }
                " - $($_.key) [$state]"
            }) -join [Environment]::NewLine
            throw "CONTENT_OS_PLANNER_MODEL nie jest ustawiony, a LM Studio ma kilka mozliwych modeli. Wybierz model planujacy w .env. Dostepne modele:`n$choices"
        }

        Set-DotEnvValue (Join-Path $Root ".env") "CONTENT_OS_PLANNER_MODEL" $requested
        Write-Host "[CONFIG] Ustawiono CONTENT_OS_PLANNER_MODEL=$requested w .env" -ForegroundColor Yellow
    }

    $matching = @($llms | Where-Object {
        ([string]$_.key -eq $requested) -or
        (@($_.loaded_instances | Where-Object { [string]$_.id -eq $requested }).Count -gt 0)
    })

    if ($matching.Count -eq 0) {
        # Recover from stale local model identifiers after LM Studio/model upgrades.
        # Prefer an already-loaded single LLM. For the historical Content OS alias,
        # migrate deterministically to the lightweight planner validated for this flow.
        $loadedLlms = @($llms | Where-Object { @($_.loaded_instances).Count -gt 0 })
        $replacement = $null

        if ($loadedLlms.Count -eq 1) {
            $replacement = [string]$loadedLlms[0].key
        } elseif ($requested -eq "content-os-planner") {
            $preferredPlanner = @($llms | Where-Object { [string]$_.key -eq "qwen/qwen3.5-9b" })
            if ($preferredPlanner.Count -eq 1) {
                $replacement = [string]$preferredPlanner[0].key
            } elseif ($llms.Count -eq 1) {
                $replacement = [string]$llms[0].key
            }
        }

        if ($replacement) {
            Write-Host "[MIGRATE] Planner '$requested' -> '$replacement'" -ForegroundColor Yellow
            $requested = $replacement
            Set-DotEnvValue (Join-Path $Root ".env") "CONTENT_OS_PLANNER_MODEL" $requested
            $matching = @($llms | Where-Object {
                ([string]$_.key -eq $requested) -or
                (@($_.loaded_instances | Where-Object { [string]$_.id -eq $requested }).Count -gt 0)
            })
        }

        if ($matching.Count -eq 0) {
            $available = ($llms | ForEach-Object { [string]$_.key }) -join ", "
            throw "Skonfigurowany CONTENT_OS_PLANNER_MODEL='$requested' nie istnieje w LM Studio. Dostepne LLM: $available"
        }
    }

    foreach ($model in $matching) {
        if (Test-LmModelLoaded $model $requested) {
            Write-Host "[OK] Model planujacy jest zaladowany: $requested" -ForegroundColor Green
            return
        }
    }

    Write-Host "[LOAD] Ladowanie modelu planujacego: $requested" -ForegroundColor Cyan
    try {
        $payload = @{ model = $requested; flash_attention = $true; echo_load_config = $true } | ConvertTo-Json
        Invoke-RestMethod -Method Post -Uri "$NativeBase/api/v1/models/load" -Headers (Get-LmHeaders) -ContentType "application/json" -Body $payload -TimeoutSec 180 | Out-Null
    } catch {
        throw "Nie udalo sie zaladowac modelu planujacego '$requested' w LM Studio. Szczegoly: $($_.Exception.Message)"
    }

    $modelsAfterLoad = @(Get-LmModels $NativeBase)
    $verified = @($modelsAfterLoad | Where-Object {
        ([string]$_.type -eq "llm") -and
        (([string]$_.key -eq $requested) -or (@($_.loaded_instances | Where-Object { [string]$_.id -eq $requested }).Count -gt 0))
    })
    foreach ($model in $verified) {
        if (Test-LmModelLoaded $model $requested) {
            Write-Host "[OK] Model planujacy zaladowany: $requested" -ForegroundColor Green
            return
        }
    }

    throw "LM Studio zakonczyl zadanie ladowania, ale model '$requested' nadal nie jest widoczny jako loaded. Content OS nie zostanie uruchomiony."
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

function Stop-ContentOsBackend() {
    $owner = Get-ContentOsPortOwner $ContentPort
    if (-not $owner) { return $false }
    try {
        $probe = Test-ContentOsRuntime $ContentUrl $LaunchConfig.WorkspaceId
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($owner.ProcessId)" -ErrorAction Stop
        $venv = (Join-Path $Root ".venv\Scripts\").TrimEnd("\")
        $exePath = [string]$process.ExecutablePath
        $commandLine = [string]$process.CommandLine
        $isRepoPython = $exePath.StartsWith($venv, [System.StringComparison]::OrdinalIgnoreCase)
        $isBackendCommand = $commandLine -match "(?i)(run\.py|uvicorn)"
        if (-not $probe.IsValid -or -not $isRepoPython -or -not $isBackendCommand) {
            Write-Host (Format-ContentOsPortConflict $ContentPort $probe.Reason $owner) -ForegroundColor Yellow
            return $false
        }

        Write-Host "[UPDATE] Zatrzymuję zweryfikowany lokalny backend Content OS (PID $($owner.ProcessId))..." -ForegroundColor Cyan
        & taskkill /PID $owner.ProcessId /T /F | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[UPDATE] taskkill nie zatrzymał zweryfikowanego backendu; nie będę otwierać przeglądarki na starej wersji." -ForegroundColor Yellow
            return $false
        }
        Start-Sleep -Milliseconds 800
        return (-not (Get-ContentOsPortOwner $ContentPort))
    } catch {
        Write-Host "[UPDATE] Nie udało się zatrzymać starego backendu: $($_.Exception.Message)" -ForegroundColor Yellow
        return $false
    }
}

Write-Host ""
Write-Host "=========================================="
Write-Host "       Content OS - start wszystkiego"
Write-Host "=========================================="
Write-Host ""

$AutoUpdateOnStart = (Get-Config "CONTENT_OS_AUTO_UPDATE_ON_START" "true").Trim().ToLowerInvariant()
$UpdateBranch = (Get-Config "CONTENT_OS_UPDATE_BRANCH" "dev").Trim()
if ($AutoUpdateOnStart -in @("1", "true", "yes", "on")) {
    $Updater = Join-Path $Root "update_windows_silent.ps1"
    if (Test-Path $Updater) {
        $CurrentBranch = (& git branch --show-current 2>$null).Trim()
        if ($LASTEXITCODE -eq 0 -and $CurrentBranch -eq $UpdateBranch) {
            $BeforeUpdateSha = (& git rev-parse HEAD 2>$null).Trim()
            Write-Host "[UPDATE] Sprawdzam aktualizacje Content OS..." -ForegroundColor Cyan
            & powershell -NoProfile -ExecutionPolicy Bypass -File $Updater -Root $Root -Branch $UpdateBranch
            if ($LASTEXITCODE -ne 0) {
                Write-Host "[UPDATE] Automatyczna aktualizacja pominieta. Startuje obecna wersje." -ForegroundColor Yellow
            } else {
                $AfterUpdateSha = (& git rev-parse HEAD 2>$null).Trim()
                if ($BeforeUpdateSha -and $AfterUpdateSha -and $BeforeUpdateSha -ne $AfterUpdateSha) {
                    Write-Host "[UPDATE] Kod zmieniony: $($BeforeUpdateSha.Substring(0,7)) -> $($AfterUpdateSha.Substring(0,7))" -ForegroundColor Green
                    $backendStopped = Stop-ContentOsBackend
                    if (-not $backendStopped -and (Get-ContentOsPortOwner $ContentPort)) {
                        throw (Format-ContentOsPortConflict $ContentPort "Updated files, but the existing backend could not be safely restarted." (Get-ContentOsPortOwner $ContentPort))
                    }
                }
                Write-Host "[OK] Aktualizacja startowa zakonczona." -ForegroundColor Green
            }
        } else {
            Write-Host "[UPDATE] Pomijam auto-update: aktualny branch '$CurrentBranch', oczekiwany '$UpdateBranch'." -ForegroundColor Yellow
        }
    }
}

if (-not (Test-Path (Join-Path $Root ".venv\Scripts\python.exe"))) {
    throw "Brak .venv. Najpierw uruchom setup_windows.bat."
}

# One-click mode owns the local LM lifecycle for this Content OS process.
# The app loads only the model needed by the current AI stage and can release
# it before manual ComfyUI generation.
$env:CONTENT_OS_LMSTUDIO_MODEL_MANAGEMENT = "true"

$PlannerBase = (Get-Config "CONTENT_OS_PLANNER_BASE_URL" "http://127.0.0.1:1234/v1").TrimEnd("/")
$LmHealth = "$PlannerBase/models"
$LmNativeBase = (Get-Config "LM_STUDIO_NATIVE_BASE_URL" "").TrimEnd("/")
if (-not $LmNativeBase) {
    if ($PlannerBase.EndsWith("/v1")) {
        $LmNativeBase = $PlannerBase.Substring(0, $PlannerBase.Length - 3).TrimEnd("/")
    } else {
        $LmNativeBase = $PlannerBase
    }
}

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

# Readiness gate: a listening LM Studio server is not enough.
# Content OS must have one unambiguous planner model configured and loaded.
Ensure-PlannerModel $LmNativeBase

# Validate and migrate Vision independently from the planner. A stale local
# alias must never survive into runtime because the native LM Studio API uses
# concrete downloaded model identifiers.
$modelsForVision = @(Get-LmModels $LmNativeBase)
$llmsForVision = @($modelsForVision | Where-Object { [string]$_.type -eq "llm" })
$PlannerModelName = (Get-Config "CONTENT_OS_PLANNER_MODEL" "").Trim()
$ConfiguredVision = (Get-Config "CONTENT_OS_VISION_MODEL" "").Trim()

function Test-LmVisionCapable($Model) {
    if (-not $Model) { return $false }
    $json = ($Model | ConvertTo-Json -Depth 8 -Compress).ToLowerInvariant()
    return (
        $json -match '"vision"\s*:\s*true' -or
        $json -match '"vision"' -or
        $json -match '"image"'
    )
}

$PlannerRow = @($llmsForVision | Where-Object { [string]$_.key -eq $PlannerModelName }) | Select-Object -First 1
$VisionRow = $null
if ($ConfiguredVision) {
    $VisionRow = @($llmsForVision | Where-Object {
        ([string]$_.key -eq $ConfiguredVision) -or
        (@($_.loaded_instances | Where-Object { [string]$_.id -eq $ConfiguredVision }).Count -gt 0)
    }) | Select-Object -First 1
}

if (-not $ConfiguredVision -or -not $VisionRow) {
    $replacementVision = $null

    if ($PlannerRow -and (Test-LmVisionCapable $PlannerRow)) {
        $replacementVision = $PlannerModelName
    } else {
        $visionCandidates = @($llmsForVision | Where-Object { Test-LmVisionCapable $_ })
        if ($visionCandidates.Count -eq 1) {
            $replacementVision = [string]$visionCandidates[0].key
        }
    }

    if ($replacementVision) {
        if ($ConfiguredVision) {
            Write-Host "[MIGRATE] Vision '$ConfiguredVision' -> '$replacementVision'" -ForegroundColor Yellow
        } else {
            Write-Host "[CONFIG] Vision korzysta z modelu: $replacementVision" -ForegroundColor Yellow
        }
        Set-DotEnvValue (Join-Path $Root ".env") "CONTENT_OS_VISION_MODEL" $replacementVision
        $ConfiguredVision = $replacementVision
        $VisionRow = @($llmsForVision | Where-Object { [string]$_.key -eq $ConfiguredVision }) | Select-Object -First 1
    } elseif ($ConfiguredVision) {
        $available = ($llmsForVision | ForEach-Object { [string]$_.key }) -join ", "
        throw "Skonfigurowany CONTENT_OS_VISION_MODEL='$ConfiguredVision' nie istnieje w LM Studio i nie znaleziono jednoznacznego modelu vision. Dostepne LLM: $available"
    } else {
        Write-Host "[INFO] Nie znaleziono jednoznacznego modelu vision. Funkcje Vision pozostana wylaczone do czasu konfiguracji." -ForegroundColor Yellow
    }
}

if ($VisionRow -and -not (Test-LmVisionCapable $VisionRow)) {
    throw "CONTENT_OS_VISION_MODEL='$ConfiguredVision' istnieje, ale LM Studio nie raportuje dla niego obslugi obrazu."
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

$CurrentContentProbe = Test-ContentOsRuntime $ContentUrl $LaunchConfig.WorkspaceId
$CurrentContentOwner = Get-ContentOsPortOwner $ContentPort
if ($CurrentContentProbe.IsValid) {
    Write-Host "[OK] Content OS i workspace '$($CurrentContentProbe.WorkspaceId)' potwierdzone; profile: $($CurrentContentProbe.ProfileIds.Count)." -ForegroundColor Green
    Open-VerifiedContentOsBrowser $CurrentContentProbe $ContentUrl
    Write-Host ""
    Write-Host "Wszystko gotowe." -ForegroundColor Green
    exit 0
}
if ($CurrentContentOwner -or (Test-ContentOsHttpReachable $ContentUrl)) {
    throw (Format-ContentOsPortConflict $ContentPort $CurrentContentProbe.Reason $CurrentContentOwner)
}

Write-Host "[START] Content OS" -ForegroundColor Cyan
$startBat = Join-Path $Root "start_windows.bat"
Start-Process -FilePath "cmd.exe" -ArgumentList @("/k", "call $Quote$startBat$Quote") -WorkingDirectory $Root | Out-Null
$readyContentOs = Wait-ContentOsRuntime $ContentUrl $LaunchConfig.WorkspaceId 60
Write-Host "[OK] Content OS i workspace '$($readyContentOs.WorkspaceId)' potwierdzone; profile: $($readyContentOs.ProfileIds.Count)." -ForegroundColor Green

Write-Host ""
Write-Host "=========================================="
Write-Host "  GOTOWE: LM Studio + ComfyUI + Content OS"
Write-Host "=========================================="
Write-Host ""
