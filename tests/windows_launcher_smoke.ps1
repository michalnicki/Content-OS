$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
. (Join-Path $Root "scripts\windows_runtime.ps1")
$script:MockMode = "normal"
$script:ObservedWorkspaceHeader = $false
$script:BrowserOpenCount = 0

function Assert-Equal($Actual, $Expected, [string]$Message) {
    if ($Actual -ne $Expected) { throw "$Message (expected '$Expected', got '$Actual')" }
}

function Assert-True([bool]$Value, [string]$Message) {
    if (-not $Value) { throw $Message }
}

function Get-ContentOsApiResponse([string]$Url, [hashtable]$Headers = $null) {
    $path = ([Uri]$Url).AbsolutePath
    if ($script:MockMode -eq "other") {
        return [pscustomobject]@{ Success = $true; Body = "plain text from an unrelated service"; StatusCode = 200; Error = "" }
    }
    if ($path -eq "/api/health") {
        return [pscustomobject]@{ Success = $true; Body = [pscustomobject]@{ ok = $true; version = "0.4.0-dev"; runtime_sha = "test" }; StatusCode = 200; Error = "" }
    }
    if ($path -eq "/api/onboarding/workspaces") {
        $workspace = if ($script:MockMode -eq "preview") {
            [pscustomobject]@{ id = "preview_workspace"; name = "Preview Workspace"; kind = "preview" }
        } else {
            [pscustomobject]@{ id = "default_workspace"; name = "Default Workspace"; kind = "default" }
        }
        return [pscustomobject]@{ Success = $true; Body = @($workspace); StatusCode = 200; Error = "" }
    }
    if ($path -eq "/api/profiles") {
        if ($Headers -and $Headers.ContainsKey("X-Workspace-ID")) {
            $script:ObservedWorkspaceHeader = $Headers["X-Workspace-ID"] -eq "default_workspace"
            if (-not $script:ObservedWorkspaceHeader) {
                return [pscustomobject]@{ Success = $false; Body = $null; StatusCode = 404; Error = "workspace not found" }
            }
        }
        $workspaceId = if ($script:MockMode -eq "preview") { "preview_workspace" } else { "default_workspace" }
        if ($script:MockMode -eq "wrong_profile" -and $Headers) { $workspaceId = "another_workspace" }
        return [pscustomobject]@{ Success = $true; Body = @([pscustomobject]@{ id = "profile-a"; workspace_id = $workspaceId }); StatusCode = 200; Error = "" }
    }
    return [pscustomobject]@{ Success = $false; Body = $null; StatusCode = 404; Error = "unknown path" }
}

function Start-Process {
    param([Parameter(Position = 0)]$FilePath)
    $script:BrowserOpenCount++
}

try {
    $saved = @{}
    foreach ($name in @("CONTENT_OS_DEMO_FIXTURES_ENABLED", "CONTENT_OS_FAKE_USER_ID", "CONTENT_OS_FAKE_WORKSPACE_ID", "DATABASE_URL")) {
        $saved[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
    }
    try {
        [Environment]::SetEnvironmentVariable("CONTENT_OS_DEMO_FIXTURES_ENABLED", "true", "Process")
        [Environment]::SetEnvironmentVariable("CONTENT_OS_FAKE_USER_ID", "preview_user", "Process")
        [Environment]::SetEnvironmentVariable("CONTENT_OS_FAKE_WORKSPACE_ID", "preview_workspace", "Process")
        [Environment]::SetEnvironmentVariable("DATABASE_URL", "sqlite:///./codex_preview.db", "Process")
        $dotEnv = @{
            CONTENT_OS_DEMO_FIXTURES_ENABLED = "false"
            CONTENT_OS_FAKE_USER_ID = "default_user"
            CONTENT_OS_FAKE_WORKSPACE_ID = "default_workspace"
            DATABASE_URL = "sqlite:///./operator-custom.db"
        }
        $config = Initialize-ContentOsNormalEnvironment $Root $dotEnv
        Assert-Equal $config.WorkspaceId "default_workspace" "Preview workspace identity was not cleared"
        Assert-Equal $config.DatabaseUrl "sqlite:///./operator-custom.db" "Configured database URL was not preserved"
        Assert-Equal ([Environment]::GetEnvironmentVariable("CONTENT_OS_DEMO_FIXTURES_ENABLED", "Process")) $null "Inherited preview fixtures flag remains set"
        Assert-Equal ([Environment]::GetEnvironmentVariable("CONTENT_OS_FAKE_USER_ID", "Process")) $null "Inherited preview user remains set"
        Assert-Equal ([Environment]::GetEnvironmentVariable("CONTENT_OS_FAKE_WORKSPACE_ID", "Process")) $null "Inherited preview workspace remains set"
        Assert-Equal ([Environment]::GetEnvironmentVariable("DATABASE_URL", "Process")) $null "Inherited preview database remains set"

        $blocked = $false
        try { $null = Initialize-ContentOsNormalEnvironment $Root @{ CONTENT_OS_DEMO_FIXTURES_ENABLED = "true" } } catch { $blocked = $true }
        Assert-True $blocked "An explicitly preview-configured .env was not rejected"
    } finally {
        foreach ($name in $saved.Keys) {
            [Environment]::SetEnvironmentVariable($name, $saved[$name], "Process")
        }
    }

    $script:MockMode = "normal"
    $script:ObservedWorkspaceHeader = $false
    $valid = Test-ContentOsRuntime "http://content-os.test" "default_workspace"
    Assert-True $valid.IsValid "Normal Content OS API context was rejected"
    Assert-True $script:ObservedWorkspaceHeader "The verifier did not check the expected X-Workspace-ID"

    $script:MockMode = "preview"
    $preview = Test-ContentOsRuntime "http://preview.test" "default_workspace"
    Assert-True (-not $preview.IsValid) "Preview Workspace was accepted"
    Assert-True ($preview.Reason -match "Preview") "Preview rejection did not explain the detected context"

    $script:MockMode = "other"
    $other = Test-ContentOsRuntime "http://other.test" "default_workspace"
    Assert-True (-not $other.IsValid) "An unrelated HTTP service was accepted"

    $script:MockMode = "wrong_profile"
    $wrongProfile = Test-ContentOsRuntime "http://wrong-profile.test" "default_workspace"
    Assert-True (-not $wrongProfile.IsValid) "A profile outside the expected workspace was accepted"

    $script:BrowserOpenCount = 0
    $denied = $false
    try { Open-VerifiedContentOsBrowser $preview "http://127.0.0.1:8000" } catch { $denied = $true }
    Assert-True $denied "An invalid context was allowed to open a browser"
    Assert-Equal $script:BrowserOpenCount 0 "An invalid context opened a browser"
    Open-VerifiedContentOsBrowser $valid "http://127.0.0.1:8000"
    Assert-Equal $script:BrowserOpenCount 1 "A verified context did not open a browser"

    $message = Format-ContentOsPortConflict 8000 "Preview Workspace" ([pscustomobject]@{ ProcessId = 12345; ProcessName = "python" })
    Assert-True ($message -match "8000" -and $message -match "12345" -and $message -match "did not stop") "Port conflict message omitted safety details"
    Write-Host "Windows launcher helper smoke passed: environment, tenant context, X-Workspace-ID, preview/other refusal, browser gate, conflict diagnostics."
} catch {
    Write-Error $_
    exit 1
}
