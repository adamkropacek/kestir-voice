[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Version, [Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Split-Path -Parent $PSScriptRoot
$assets = @(Get-ChildItem "$root\.build\release\*\KESTIR-Voice-windows-x64.zip" -File)
if ($assets.Count -ne 1) { throw 'Expected one freshly built ZIP' }
$dir = Join-Path $env:TEMP ('Voice clean ' + [Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($dir)
& tar.exe -xf $assets[0].FullName -C $dir
if ($LASTEXITCODE) { throw 'Could not extract the ZIP' }
$bundle = Join-Path $dir 'KESTIR Voice'
$exe = Join-Path $bundle 'KESTIR Voice.exe'
foreach ($file in $exe, "$bundle\VoiceHost.exe") {
    if ([Reflection.AssemblyName]::GetAssemblyName($file).Version.ToString() -ne "$Version.0") {
        throw 'Incorrect executable version'
    }
}
$process = Start-Process -FilePath $exe -WorkingDirectory $dir -ArgumentList '--self-test' -PassThru -Wait
if ($process.ExitCode -ne 0) { throw "Extracted app failed with exit code $($process.ExitCode)" }
$env:PATH = "$bundle\tools;$env:PATH"
$env:HF_HUB_OFFLINE = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$tests = Join-Path $dir 'test-only'
& uv pip install --only-binary=:all: --python 3.12 --target $tests pytest==9.2.0 httpx==0.29.0
if ($LASTEXITCODE) { throw 'Test dependencies failed' }
Push-Location $root
try {
    & "$bundle\python\python.exe" -I -B -X utf8 -c "import sys,meetings; sys.path.append(sys.argv[1]); meetings.__path__.append('meetings'); import pytest; sys.exit(pytest.main(['-p','no:cacheprovider','-q','-rs','meetings/tests/test_local.py','meetings/tests/test_speech.py','meetings/tests/test_winfiles.py','meetings/tests/test_capture.py::JobTests','meetings/tests/test_languages.py']))" $tests
    if ($LASTEXITCODE) { throw 'Windows tests failed' }
} finally { Pop-Location }
[void][IO.Directory]::CreateDirectory($Output)
Copy-Item -LiteralPath $assets[0].FullName -Destination "$Output\KESTIR-Voice-windows-x64.zip"
Write-Output 'PASS Windows ZIP, version, launcher, native messaging and tests'
