param(
    [Parameter(Mandatory=$true)][string]$Root,
    [string]$Branch = "dev",
    [switch]$NoBrowserReload
)

$ErrorActionPreference = "Stop"
Set-Location $Root
$RuntimeDir = Join-Path $Root ".runtime"
$StatusFile = Join-Path $RuntimeDir "update_status.json"
New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null

function Write-Status([string]$State, [string]$Message, [string]$Sha = "") {
    $payload = @{
        state = $State
        message = $Message
        sha = $Sha
        pid = $PID
        updated_at = (Get-Date).ToString("o")
    } | ConvertTo-Json
    Set-Content -LiteralPath $StatusFile -Value $payload -Encoding UTF8
}

try {
    Write-Status "checking" "Sprawdzam repozytorium..."

    $currentBranch = (git branch --show-current).Trim()
    if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie odczytac aktualnego brancha." }
    if ($currentBranch -ne $Branch) {
        throw "Aktualizacja dziala tylko na branchu '$Branch'. Aktualny branch: '$currentBranch'."
    }

    $dirty = git status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie sprawdzic lokalnych zmian." }
    if ($dirty) {
        $files = @($dirty | ForEach-Object {
            if ($_.Length -gt 3) { $_.Substring(3).Trim() } else { $_.Trim() }
        }) -join ", "
        throw "Repozytorium ma lokalne zmiany w sledzonych plikach. Blokujace pliki: $files"
    }

    Write-Status "fetching" "Pobieram najnowsza wersje..."
    git fetch origin $Branch
    if ($LASTEXITCODE -ne 0) { throw "git fetch nie powiodl sie." }

    $before = (git rev-parse HEAD).Trim()
    $remote = (git rev-parse "origin/$Branch").Trim()

    if ($before -eq $remote) {
        Write-Status "up_to_date" "Content OS jest juz aktualny." $before
        exit 0
    }

    git merge-base --is-ancestor $before $remote
    if ($LASTEXITCODE -ne 0) {
        throw "Lokalny branch nie jest prostym przodkiem origin/$Branch. Aktualizacja wymaga recznego sprawdzenia."
    }

    Write-Status "updating" "Aktualizuje Content OS..."
    git pull --ff-only origin $Branch
    if ($LASTEXITCODE -ne 0) { throw "git pull --ff-only nie powiodl sie." }

    $python = Join-Path $Root ".venv\Scripts\python.exe"
    if (Test-Path $python) {
        Write-Status "dependencies" "Sprawdzam zaleznosci..."
        & $python -m pip install -r (Join-Path $Root "requirements.txt") --disable-pip-version-check | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Aktualizacja zaleznosci nie powiodla sie." }
    }

    $after = (git rev-parse HEAD).Trim()
    Set-Content -LiteralPath (Join-Path $RuntimeDir "reload.flag") -Value $after -Encoding UTF8

    # Uvicorn runs with reload=True in local development. Touching main.py after
    # the update guarantees a backend reload even when the pulled commit only
    # changed static assets or templates.
    $mainPy = Join-Path $Root "app\main.py"
    if (Test-Path $mainPy) {
        (Get-Item $mainPy).LastWriteTime = Get-Date
    }

    Write-Status "complete" "Aktualizacja zakonczona. Przeladowuje Content OS..." $after
} catch {
    Write-Status "error" $_.Exception.Message
    exit 1
}
