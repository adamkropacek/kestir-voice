[CmdletBinding()]
param([string]$Cache, [string]$Output)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Split-Path -Parent $PSScriptRoot
if (-not $Cache) { $Cache = Join-Path $root '.build\cache' }
if (-not $Output) { $Output = Join-Path $root '.build\release' }
if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 is required' }
function Get-Asset($name, $url, $hash) {
    $file = Join-Path $Cache $name
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        & curl.exe -fsSL --retry 2 --max-time 1200 $url -o "$file.part"
        if ($LASTEXITCODE -or (Get-FileHash -LiteralPath "$file.part").Hash -ne $hash) { throw "Download failed: $name" }
        Move-Item -LiteralPath "$file.part" -Destination $file
    }
    if ((Get-FileHash -LiteralPath $file).Hash -ne $hash) { throw "Unexpected SHA256 for $name" }
    return $file
}
$base = Join-Path $Output ([Guid]::NewGuid().ToString('N').Substring(0,8))
$bundle = Join-Path $base 'KESTIR Voice'
$code = Join-Path $bundle 'app'
foreach ($dir in $Cache, "$Cache\model", "$bundle\tools", "$bundle\python", "$bundle\model",
    "$code\meetings\static\fonts", "$code\companion", "$bundle\extension\fonts", "$base\ffmpeg") {
    [void][IO.Directory]::CreateDirectory($dir)
}
$python = Get-Asset 'python.zip' 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'
$media = Get-Asset 'media.zip' 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip' 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
& tar.exe -xf $python -C "$bundle\python"
if ($LASTEXITCODE) { throw 'Cannot unpack Python' }
& tar.exe -xf $media -C "$base\ffmpeg"
if ($LASTEXITCODE) { throw 'Cannot unpack FFmpeg' }
$ff = "$base\ffmpeg\ffmpeg-9.1-essentials_build"
Copy-Item -LiteralPath "$ff\bin\ffmpeg.exe","$ff\bin\ffprobe.exe","$ff\LICENSE","$ff\README.txt" -Destination "$bundle\tools"
$hashes = @{
    'model.bin'='3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671'
    'config.json'='b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828'
    'vocabulary.txt'='34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913'
    'tokenizer.json'='fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab'
}
foreach ($name in $hashes.Keys) {
    $src = Get-Asset "model\$name" "https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/$name" $hashes[$name]
    Copy-Item -LiteralPath $src -Destination "$bundle\model"
}
Set-Content -LiteralPath "$bundle\python\python312._pth" -Encoding ASCII -Value @('python312.zip','.','..\packages','..\app')
& uv pip install --only-binary=:all: --python 3.12 --target "$bundle\packages" --no-installer-metadata -r "$PSScriptRoot\requirements.txt"
if ($LASTEXITCODE) { throw 'Cannot assemble runtime dependencies' }

# Only source files and shared assets go into the portable app. Never copy user state.
foreach ($file in '__init__.py','api.py','archive.py','bot.png','capture.js','capture.py','filelock.py',
        'live.py','local.py','recovery.py','speech.py','voices.py','win_desktop.py','worker.py') {
    Copy-Item -LiteralPath "$root\meetings\$file" -Destination "$code\meetings"
}
foreach ($file in '__init__.py','decisions.py','manager.py') {
    Copy-Item -LiteralPath "$root\companion\$file" -Destination "$code\companion"
}
foreach ($part in 'meetings\static','extension') {
    $target = if ($part -eq 'extension') { "$bundle\extension" } else { "$code\meetings\static" }
    Get-ChildItem -LiteralPath "$root\$part" -File | Where-Object { $_.Extension -in '.js','.css','.html' -or $_.Name -in 'icon.png','manifest.json' } | Copy-Item -Destination $target
    Get-ChildItem -LiteralPath "$root\$part\fonts" -File | Where-Object { $_.Extension -eq '.woff2' -or $_.Name -like '*-OFL.txt' } | Copy-Item -Destination "$target\fonts"
}
$sample = "$root\meetings\static\sample.wav"
if ((Test-Path -LiteralPath $sample) -and (Get-FileHash -LiteralPath $sample).Hash -eq 'c4acdf00db49f9b2132a8bf389bb775ae3d868cc376ec29714e3d2cc50e97970') {
    Copy-Item -LiteralPath $sample -Destination "$code\meetings\static"
}
Copy-Item -LiteralPath "$root\LICENSE","$root\THIRD_PARTY_NOTICES.txt","$PSScriptRoot\START.txt" -Destination $bundle
Copy-Item -LiteralPath "$PSScriptRoot\Whisper-LICENSE.txt" -Destination "$bundle\model"
& "$PSScriptRoot\compile.ps1" -Bundle $bundle
if ($LASTEXITCODE) { throw 'Launcher test failed' }
$zip = "$base\KESTIR-Voice-windows-x64.zip"
& "$bundle\python\python.exe" -I -B -X utf8 "$PSScriptRoot\pack.py" $bundle $zip
if ($LASTEXITCODE) { throw 'Packaging failed' }
Write-Output $zip
(Get-FileHash -LiteralPath $zip).Hash
