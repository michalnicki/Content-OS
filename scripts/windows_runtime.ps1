Set-StrictMode -Version Latest

function Read-ContentOsDotEnv([string]$Path) {
    $map = @{}
    if (-not (Test-Path -LiteralPath $Path)) { return $map }
    foreach ($line in Get-Content -LiteralPath $Path) {
        $trim = $line.Trim()
        if (-not $trim -or $trim.StartsWith("#")) { continue }
        $idx = $trim.IndexOf("=")
        if ($idx -lt 1) { continue }
        $key = $trim.Substring(0, $idx).Trim()
        $value = $trim.Substring($idx + 1).Trim()
        if (($value.StartsWith('"') -and $value.EndsWith('"')) -or
            ($value.StartsWith("'") -and $value.EndsWith("'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        $map[$key] = $value
    }
    return $map
}

function Get-ContentOsConfigValue([string]$Name, [hashtable]$DotEnv, [string]$Default = "") {
    $processValue = [Environment]::GetEnvironmentVariable($Name, "Process")
    if ($processValue) { return $processValue.Trim() }
    if ($DotEnv.ContainsKey($Name) -and $DotEnv[$Name]) { return ([string]$DotEnv[$Name]).Trim() }
    return $Default
}

function Test-ContentOsPreviewDatabase([string]$Value) {
    return $Value -match '(?i)(^|[\\/])codex_preview\.db(?:$|[?#])'
}

function Initialize-ContentOsNormalEnvironment([string]$Root, [hashtable]$DotEnv = $null) {
    if ($null -eq $DotEnv) { $DotEnv = Read-ContentOsDotEnv (Join-Path $Root ".env") }

    $processDemo = [Environment]::GetEnvironmentVariable("CONTENT_OS_DEMO_FIXTURES_ENABLED", "Process")
    if ($processDemo -match '^(?i:true|1|yes|on)$') {
        if ($DotEnv.ContainsKey("CONTENT_OS_DEMO_FIXTURES_ENABLED") -and
            $DotEnv["CONTENT_OS_DEMO_FIXTURES_ENABLED"] -match '^(?i:true|1|yes|on)$') {
            throw "Normal launcher refused Preview mode: .env enables CONTENT_OS_DEMO_FIXTURES_ENABLED. Set it to false for normal startup."
        }
        [Environment]::SetEnvironmentVariable("CONTENT_OS_DEMO_FIXTURES_ENABLED", $null, "Process")
        Write-Host "[CONFIG] Cleared inherited preview flag from the launcher process." -ForegroundColor Yellow
    }

    foreach ($name in @("CONTENT_OS_FAKE_USER_ID", "CONTENT_OS_FAKE_WORKSPACE_ID")) {
        $processValue = [Environment]::GetEnvironmentVariable($name, "Process")
        if ($processValue -in @("preview_user", "preview_workspace")) {
            $fileValue = if ($DotEnv.ContainsKey($name)) { [string]$DotEnv[$name] } else { "" }
            if ($fileValue -in @("preview_user", "preview_workspace")) {
                throw "Normal launcher refused preview identity from .env ($name). Correct the local configuration."
            }
            [Environment]::SetEnvironmentVariable($name, $null, "Process")
            Write-Host "[CONFIG] Cleared inherited preview identity from the launcher process ($name)." -ForegroundColor Yellow
        }
    }

    $processDatabase = [Environment]::GetEnvironmentVariable("DATABASE_URL", "Process")
    if ($processDatabase -and (Test-ContentOsPreviewDatabase $processDatabase)) {
        $fileDatabase = if ($DotEnv.ContainsKey("DATABASE_URL")) { [string]$DotEnv["DATABASE_URL"] } else { "" }
        if ($fileDatabase -and (Test-ContentOsPreviewDatabase $fileDatabase)) {
            throw "Normal launcher refused codex_preview.db. Set DATABASE_URL in .env to the operator database."
        }
        [Environment]::SetEnvironmentVariable("DATABASE_URL", $null, "Process")
        Write-Host "[CONFIG] Cleared inherited codex_preview.db; preserving .env or the normal default." -ForegroundColor Yellow
    }

    $demo = Get-ContentOsConfigValue "CONTENT_OS_DEMO_FIXTURES_ENABLED" $DotEnv "false"
    $userId = Get-ContentOsConfigValue "CONTENT_OS_FAKE_USER_ID" $DotEnv "default_user"
    $workspaceId = Get-ContentOsConfigValue "CONTENT_OS_FAKE_WORKSPACE_ID" $DotEnv "default_workspace"
    $databaseUrl = Get-ContentOsConfigValue "DATABASE_URL" $DotEnv "sqlite:///./content_os.db"

    if ($demo -match '^(?i:true|1|yes|on)$' -or $userId -eq "preview_user" -or $workspaceId -eq "preview_workspace") {
        throw "Normal launcher refused Preview Workspace. Check CONTENT_OS_DEMO_FIXTURES_ENABLED and CONTENT_OS_FAKE_* in .env."
    }
    if (Test-ContentOsPreviewDatabase $databaseUrl) {
        throw "Normal launcher refused codex_preview.db. Check DATABASE_URL in .env or the process environment."
    }

    return [pscustomobject]@{
        UserId = $userId
        WorkspaceId = $workspaceId
        DatabaseUrl = $databaseUrl
    }
}

function Get-ContentOsPortOwner([int]$Port = 8000) {
    $ownerProcessId = 0
    try {
        $connection = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($connection) { $ownerProcessId = [int]$connection.OwningProcess }
    } catch { }

    if ($ownerProcessId -le 0) {
        try {
            $line = (& netstat.exe -ano -p tcp 2>$null | Select-String -Pattern "^\s*TCP\s+\S+:$Port\s+\S+\s+LISTENING\s+(\d+)\s*$" | Select-Object -First 1)
            if ($line -and $line.Matches.Count -gt 0) { $ownerProcessId = [int]$line.Matches[0].Groups[1].Value }
        } catch { }
    }
    if ($ownerProcessId -le 0) { return $null }

    $processName = "unknown"
    try { $processName = (Get-Process -Id $ownerProcessId -ErrorAction Stop).ProcessName } catch { }
    $commandLine = ""
    try { $commandLine = [string](Get-CimInstance Win32_Process -Filter "ProcessId=$ownerProcessId" -ErrorAction Stop).CommandLine } catch { }
    return [pscustomobject]@{ Port = $Port; ProcessId = $ownerProcessId; ProcessName = $processName; CommandLine = $commandLine }
}

function Get-ContentOsApiResponse([string]$Url, [hashtable]$Headers = $null) {
    try {
        $parameters = @{ Method = "Get"; Uri = $Url; TimeoutSec = 3; ErrorAction = "Stop" }
        if ($Headers) { $parameters.Headers = $Headers }
        $body = Invoke-RestMethod @parameters
        return [pscustomobject]@{ Success = $true; Body = $body; StatusCode = 200; Error = "" }
    } catch {
        $statusCode = 0
        try { $statusCode = [int]$_.Exception.Response.StatusCode } catch { }
        return [pscustomobject]@{ Success = $false; Body = $null; StatusCode = $statusCode; Error = $_.Exception.Message }
    }
}

function Test-ContentOsHasProperties($Value, [string[]]$Names) {
    if ($null -eq $Value) { return $false }
    $properties = @($Value.PSObject.Properties | ForEach-Object { $_.Name })
    foreach ($name in $Names) {
        if ($name -notin $properties) { return $false }
    }
    return $true
}

function Test-ContentOsRuntime([string]$BaseUrl = "http://127.0.0.1:8000", [string]$ExpectedWorkspaceId = "default_workspace") {
    $base = $BaseUrl.TrimEnd("/")
    $health = Get-ContentOsApiResponse "$base/api/health"
    if (-not $health.Success -or $null -eq $health.Body -or
        -not (Test-ContentOsHasProperties $health.Body @("ok", "version", "runtime_sha")) -or
        $health.Body.ok -ne $true -or -not $health.Body.version) {
        return [pscustomobject]@{ IsValid = $false; Reason = "Content OS identity was not confirmed by the expected /api/health response."; WorkspaceId = ""; ProfileIds = @() }
    }

    $workspaces = Get-ContentOsApiResponse "$base/api/onboarding/workspaces"
    if (-not $workspaces.Success) {
        return [pscustomobject]@{ IsValid = $false; Reason = "Content OS did not return the operator workspace list: $($workspaces.Error)"; WorkspaceId = ""; ProfileIds = @() }
    }
    $workspaceRows = @($workspaces.Body)
    $workspaceRows = @($workspaceRows | Where-Object { Test-ContentOsHasProperties $_ @("id", "kind") })
    $matchingWorkspace = @($workspaceRows | Where-Object { [string]$_.id -eq $ExpectedWorkspaceId } | Select-Object -First 1)
    if ($matchingWorkspace.Count -eq 0) {
        $previewRows = @($workspaceRows | Where-Object { [string]$_.kind -eq "preview" -or [string]$_.id -eq "preview_workspace" })
        $reason = if ($previewRows.Count -gt 0) { "Preview Workspace is running, but the launcher expects workspace '$ExpectedWorkspaceId'." } else { "The API did not return expected workspace '$ExpectedWorkspaceId' for its current identity." }
        return [pscustomobject]@{ IsValid = $false; Reason = $reason; WorkspaceId = ""; ProfileIds = @() }
    }
    if ([string]$matchingWorkspace[0].kind -eq "preview") {
        return [pscustomobject]@{ IsValid = $false; Reason = "Expected workspace '$ExpectedWorkspaceId' is a Preview Workspace."; WorkspaceId = $ExpectedWorkspaceId; ProfileIds = @() }
    }

    $defaultProfiles = Get-ContentOsApiResponse "$base/api/profiles"
    if (-not $defaultProfiles.Success) {
        return [pscustomobject]@{ IsValid = $false; Reason = "Could not read profiles in the API's default context: $($defaultProfiles.Error)"; WorkspaceId = ""; ProfileIds = @() }
    }
    $defaultRows = @($defaultProfiles.Body)
    if (@($defaultRows | Where-Object { -not (Test-ContentOsHasProperties $_ @("id", "workspace_id")) }).Count -gt 0) {
        return [pscustomobject]@{ IsValid = $false; Reason = "The default profile API response did not match Content OS."; WorkspaceId = ""; ProfileIds = @() }
    }
    if (@($defaultRows | Where-Object { [string]$_.workspace_id -ne $ExpectedWorkspaceId }).Count -gt 0) {
        return [pscustomobject]@{ IsValid = $false; Reason = "Default API context returned profiles outside expected workspace '$ExpectedWorkspaceId'."; WorkspaceId = ""; ProfileIds = @() }
    }

    $scopedProfiles = Get-ContentOsApiResponse "$base/api/profiles" @{ "X-Workspace-ID" = $ExpectedWorkspaceId }
    if (-not $scopedProfiles.Success) {
        return [pscustomobject]@{ IsValid = $false; Reason = "API rejected X-Workspace-ID='$ExpectedWorkspaceId'; membership was not confirmed."; WorkspaceId = ""; ProfileIds = @() }
    }
    $scopedRows = @($scopedProfiles.Body)
    if (@($scopedRows | Where-Object { -not (Test-ContentOsHasProperties $_ @("id", "workspace_id")) }).Count -gt 0) {
        return [pscustomobject]@{ IsValid = $false; Reason = "The X-Workspace-ID profile response did not match Content OS."; WorkspaceId = ""; ProfileIds = @() }
    }
    if (@($scopedRows | Where-Object { [string]$_.workspace_id -ne $ExpectedWorkspaceId }).Count -gt 0) {
        return [pscustomobject]@{ IsValid = $false; Reason = "The X-Workspace-ID response included a profile outside '$ExpectedWorkspaceId'."; WorkspaceId = ""; ProfileIds = @() }
    }
    $defaultIds = @($defaultRows | ForEach-Object { [string]$_.id } | Sort-Object)
    $scopedIds = @($scopedRows | ForEach-Object { [string]$_.id } | Sort-Object)
    if (($defaultIds -join '|') -ne ($scopedIds -join '|')) {
        return [pscustomobject]@{ IsValid = $false; Reason = "The profile context changed after setting X-Workspace-ID='$ExpectedWorkspaceId'."; WorkspaceId = ""; ProfileIds = @() }
    }

    return [pscustomobject]@{ IsValid = $true; Reason = "Content OS workspace '$ExpectedWorkspaceId' confirmed."; WorkspaceId = $ExpectedWorkspaceId; ProfileIds = $scopedIds }
}

function Test-ContentOsHttpReachable([string]$BaseUrl = "http://127.0.0.1:8000") {
    try {
        $null = Invoke-WebRequest -UseBasicParsing -Uri "$($BaseUrl.TrimEnd('/'))/api/health" -TimeoutSec 2 -ErrorAction Stop
        return $true
    } catch {
        return ($_.Exception.Response -ne $null)
    }
}

function Format-ContentOsPortConflict([int]$Port, [string]$Reason, $Owner = $null) {
    $ownerText = if ($Owner) { " PID $($Owner.ProcessId) ($($Owner.ProcessName))." } else { " PID unavailable." }
    return "[ERROR] Port $Port is occupied.$ownerText $Reason The browser was not opened and the launcher did not stop the process. Close the correct instance from its own terminal (Ctrl+C), or identify the PID in Task Manager; retry after the port is free."
}

function Wait-ContentOsRuntime([string]$BaseUrl, [string]$ExpectedWorkspaceId, [int]$TimeoutSeconds = 60) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $lastProbe = $null
    while ((Get-Date) -lt $deadline) {
        $lastProbe = Test-ContentOsRuntime $BaseUrl $ExpectedWorkspaceId
        if ($lastProbe.IsValid) { return $lastProbe }
        Start-Sleep -Seconds 1
    }
    $owner = Get-ContentOsPortOwner
    $reason = if ($lastProbe) { $lastProbe.Reason } else { "The API did not respond." }
    throw (Format-ContentOsPortConflict 8000 $reason $owner)
}

function Open-VerifiedContentOsBrowser($Probe, [string]$Url) {
    if (-not $Probe -or -not $Probe.IsValid) { throw "Refusing to open a browser before confirming the expected Content OS context." }
    Start-Process $Url | Out-Null
}
