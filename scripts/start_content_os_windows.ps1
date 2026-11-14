param([switch]$NoBrowser)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
. (Join-Path $Root "scripts\windows_runtime.ps1")

try {
    $launchConfig = Initialize-ContentOsNormalEnvironment $Root
    $contentUrl = "http://127.0.0.1:8000"
    $python = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        throw "Missing .venv\Scripts\python.exe. Run setup_windows.bat first."
    }

    $existing = Test-ContentOsRuntime $contentUrl $launchConfig.WorkspaceId
    $owner = Get-ContentOsPortOwner 8000
    if ($existing.IsValid) {
        Write-Host "[OK] Verified Content OS: workspace '$($existing.WorkspaceId)', profile count $($existing.ProfileIds.Count)." -ForegroundColor Green
        if (-not $NoBrowser) { Open-VerifiedContentOsBrowser $existing $contentUrl }
        exit 0
    }
    if ($owner -or (Test-ContentOsHttpReachable $contentUrl)) {
        throw (Format-ContentOsPortConflict 8000 $existing.Reason $owner)
    }

    Write-Host "[START] Normal Content OS at http://127.0.0.1:8000" -ForegroundColor Cyan
    Write-Host "[INFO] Preserving the DATABASE_URL configured for normal startup." -ForegroundColor DarkGray
    $backend = Start-Process -FilePath $python -ArgumentList @("run.py") -WorkingDirectory $Root -NoNewWindow -PassThru

    $deadline = (Get-Date).AddSeconds(60)
    $verified = $false
    while ((Get-Date) -lt $deadline) {
        if ($backend.HasExited) { throw "Backend exited with code $($backend.ExitCode) before API verification." }
        $probe = Test-ContentOsRuntime $contentUrl $launchConfig.WorkspaceId
        if ($probe.IsValid) {
            $verified = $true
            Write-Host "[OK] Content OS workspace '$($probe.WorkspaceId)' confirmed; profiles: $($probe.ProfileIds.Count)." -ForegroundColor Green
            if (-not $NoBrowser) { Open-VerifiedContentOsBrowser $probe $contentUrl }
            break
        }
        Start-Sleep -Seconds 1
    }
    if (-not $verified) {
        $owner = Get-ContentOsPortOwner 8000
        throw (Format-ContentOsPortConflict 8000 $probe.Reason $owner)
    }

    $backend.WaitForExit()
    exit $backend.ExitCode
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
