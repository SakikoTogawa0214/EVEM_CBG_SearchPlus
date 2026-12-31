[CmdletBinding()]
param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$SpecFile = Join-Path $ProjectRoot "EVEM_CBG_SearchPlus.spec"
$InstallerScript = Join-Path $ProjectRoot "EVEM_CBG_SearchPlus.iss"
# Keep previous builds intact and never merge stale DLLs into a new release.
$BuildId = Get-Date -Format "yyyyMMdd-HHmmss-fff"
$DistPath = Join-Path $ProjectRoot "dist\releases\$BuildId"
$WorkPath = Join-Path $ProjectRoot "build\releases\$BuildId"
$AppDir = Join-Path $DistPath "EVEM_CBG_SearchPlus"
$AppExe = Join-Path $AppDir "EVEM_CBG_SearchPlus.exe"
$PreviousReleaseDir = $env:EVECBG_RELEASE_DIR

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

    Write-Host "[1/3] Building the fast-start onedir application..."
    & $Python -m PyInstaller --distpath $DistPath --workpath $WorkPath $SpecFile
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $AppExe)) {
        throw "PyInstaller failed to produce: $AppExe"
    }

    # Keep the same license files in the portable directory and the installer.
    Copy-Item -LiteralPath (Join-Path $ProjectRoot "LICENSE") -Destination (Join-Path $AppDir "LICENSE.txt")
    Copy-Item -LiteralPath (Join-Path $ProjectRoot "LICENSE.zh-CN.txt") -Destination $AppDir

    Write-Host "[2/3] Checking bundled Qt DLLs, TLS initialization and application startup..."
    $env:EVECBG_RELEASE_DIR = $AppDir
    & $Python -m unittest tests.test_release_bundle -v
    if ($LASTEXITCODE -ne 0) {
        throw "Release startup verification failed; installer was not created."
    }

    if ($SkipInstaller) {
        Write-Host "Onedir application created: $AppExe"
        return
    }

    $Iscc = Find-InnoCompiler
    if (-not $Iscc) {
        throw "Inno Setup 6 was not found. Install it and rerun, or use -SkipInstaller."
    }

    Write-Host "[3/3] Building the single-file installer..."
    & $Iscc "/DMyAppSourceDir=$AppDir" "/O$DistPath\installer" $InstallerScript
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup failed."
    }

    Write-Host "Release installer created under $DistPath\installer."
}
finally {
    $env:EVECBG_RELEASE_DIR = $PreviousReleaseDir
    Pop-Location
}
