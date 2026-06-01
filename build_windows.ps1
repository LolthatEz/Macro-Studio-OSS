param(
    [string]$PythonExe = "python",
    [switch]$OneFile
)

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "Building Macro Studio executable..."

if (Test-Path ".\macro_recorder.spec") {
    & $PythonExe -m PyInstaller .\macro_recorder.spec --noconfirm --clean
} else {
    $args = @(
        "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--name", "MacroStudio",
        "--windowed",
        "--collect-all", "pytesseract",
        "--hidden-import", "macro_studio.storage",
        "--hidden-import", "macro_studio.schema",
        "--hidden-import", "macro_studio.engine",
        "--hidden-import", "macro_studio.checks",
        ".\macro_recorder.py"
    )
    if ($OneFile) {
        $args += "--onefile"
    }
    & $PythonExe @args
}

Write-Host "Build complete. Output is in .\dist"

