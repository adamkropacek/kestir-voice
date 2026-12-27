[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Bundle)
$ErrorActionPreference = 'Stop'
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
# The supplied artwork is already a square PNG. Wrap it in the ICO directory format.
$png = [IO.File]::ReadAllBytes("$PSScriptRoot\..\extension\icon.png")
$icon = Join-Path $Bundle 'Voice.ico'
$writer = New-Object IO.BinaryWriter([IO.File]::Open($icon, [IO.FileMode]::Create))
try {
    $writer.Write([byte[]](0,0,1,0,1,0,$png[19],$png[23],0,0,1,0,32,0))
    $writer.Write([int]$png.Length)
    $writer.Write([int]22)
    $writer.Write($png)
} finally { $writer.Dispose() }
$common = @('/nologo','/platform:x64','/optimize+','/utf8output','/codepage:65001',"/win32icon:$icon",
            "/win32manifest:$PSScriptRoot\app.manifest",'/r:System.Windows.Forms.dll','/r:System.Drawing.dll',"$PSScriptRoot\Voice.cs")
& $compiler /target:winexe "/out:$Bundle\KESTIR Voice.exe" @common
if ($LASTEXITCODE) { throw 'Launcher compilation failed' }
& $compiler /target:exe /define:HOST "/out:$Bundle\VoiceHost.exe" @common
if ($LASTEXITCODE) { throw 'Chrome host compilation failed' }
Copy-Item -LiteralPath "$PSScriptRoot\co.kestir.voice.local.json.in" -Destination "$Bundle\co.kestir.voice.local.json"
$smoke = Start-Process -FilePath "$Bundle\KESTIR Voice.exe" -ArgumentList '--self-test' -WorkingDirectory $Bundle -PassThru -Wait
if ($smoke.ExitCode -ne 0) { throw "Desktop verification failed with code $($smoke.ExitCode)" }
Write-Output 'PASS launcher, fresh login tickets, native Chrome host, clean exit'
