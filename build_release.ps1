[CmdletBinding()]
param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$SpecFile = Join-Path $ProjectRoot "EVEM_CBG_SearchPlus.spec"
$InstallerScript = Join-Path $ProjectRoot "EVEM_CBG_SearchPlus.iss"
$AppExe = Join-Path $ProjectRoot "dist\EVEM_CBG_SearchPlus\EVEM_CBG_SearchPlus.exe"

function Find-InnoCompiler {
    $Command = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue
    if ($Command) {
        return $Command.Source
    }

    $Candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    return $Candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}

if (-not (Test-Path $Python)) {
    throw "Project virtual environment was not found: $Python"
}

Push-Location $ProjectRoot
try {
    & $Python -c "import PyInstaller"
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller is missing. Run: .venv\Scripts\pip install -r requirements-build.txt"
    }

    Write-Host "[1/2] Building the fast-start onedir application..."
    & $Python -m PyInstaller --noconfirm --clean $SpecFile
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $AppExe)) {
        throw "PyInstaller failed to produce: $AppExe"
    }

    if ($SkipInstaller) {
        Write-Host "Onedir application created: $AppExe"
        return
    }

    $Iscc = Find-InnoCompiler
    if (-not $Iscc) {
        throw "Inno Setup 6 was not found. Install it and rerun, or use -SkipInstaller."
    }

    Write-Host "[2/2] Building the single-file installer..."
    & $Iscc $InstallerScript
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup failed."
    }

    Write-Host "Release installer created under dist\installer."
}
finally {
    Pop-Location
}
