$ErrorActionPreference = 'Stop'
$native = (Resolve-Path 'dist/yongbongE-Setup-v0.29.2.exe').Path
$old = (Resolve-Path 'dist/yongbongE-Setup-v0.11.exe').Path
$reg = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\TinyFtpDrive.0.1_is1'
$hybrid = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\yongbongE.Hybrid.027_is1'
$logs = Join-Path $env:RUNNER_TEMP 'install-tests'
New-Item -ItemType Directory -Force $logs | Out-Null
function Run-Setup([string]$exe, [string]$name, [bool]$success, [string]$extra = '') {
    $log = Join-Path $logs "$name.log"
    $p = Start-Process -FilePath $exe -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=""$log"" $extra" -PassThru
    if (!$p.WaitForExit(120000)) { throw "Installer timed out: $name" }
    if (Test-Path $log) { Get-Content $log | Select-Object -Last 14 | Write-Host }
    if (($p.ExitCode -eq 0) -ne $success) { throw "Unexpected exit code $($p.ExitCode): $name" }
    Write-Host "PASS: $name ($($p.ExitCode))"
}
function Check-Native {
    if ((Get-ItemProperty $reg).DisplayVersion -ne '0.29.2') { throw 'wrong installed version' }
    $path = Join-Path (Get-ItemProperty $reg).InstallLocation 'yongbongE.exe'
    $built = 'src/TinyFtpDrive/bin/Release/net48/yongbongE.exe'
    if ((Get-FileHash $path).Hash -ne (Get-FileHash $built).Hash) { throw 'installed executable mismatch' }
}
# Actual prior native version, same product ID.
Run-Setup $old 'old-native-install' $true
$oldPath = Join-Path (Get-ItemProperty $reg).InstallLocation 'yongbongE.exe'
$lock = [IO.File]::Open($oldPath, 'Open', 'Read', 'Read')
try { Run-Setup $native 'locked-target-must-block' $false } finally { $lock.Dispose() }
Run-Setup $native 'native-upgrade-after-unlock' $true
Check-Native
Run-Setup $native 'native-reinstall' $true
Check-Native
# Test the legacy Hybrid registry/uninstaller migration with a small real Inno fixture; no rclone binary shipped.
$fixture = @'
[Setup]
AppId=yongbongE.Hybrid.027
AppName=yongbongE Hybrid
AppVersion=0.28.0
DefaultDirName={autopf}\yongbongE-Hybrid
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
OutputDir=dist
OutputBaseFilename=hybrid-fixture
[Files]
Source: "src\TinyFtpDrive\bin\Release\net48\yongbongE.exe"; DestDir: "{app}"; DestName: "rclone.exe"
'@
[IO.File]::WriteAllText('hybrid-fixture.iss', $fixture)
& 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe' 'hybrid-fixture.iss'
if ($LASTEXITCODE -ne 0) { throw 'fixture compile failed' }
Run-Setup (Resolve-Path 'dist/hybrid-fixture.exe').Path 'hybrid-fixture-install' $true
$hybridPath = Join-Path (Get-ItemProperty $hybrid).InstallLocation 'rclone.exe'
$cache = Join-Path $env:LOCALAPPDATA 'yongbongE\HybridCache\fixture\vfsMeta\ftp'
New-Item -ItemType Directory -Force $cache | Out-Null
$meta = Join-Path $cache 'video.bin'
Set-Content $meta '{"Dirty":true}'
Run-Setup $native 'hybrid-dirty-cache-must-block' $false '/MIGRATEHYBRID'
if (!(Test-Path $hybrid) -or !(Test-Path $meta)) { throw 'dirty migration removed data' }
Set-Content $meta '{"Dirty":false}'
$lock = [IO.File]::Open($hybridPath, 'Open', 'Read', 'Read')
try { Run-Setup $native 'hybrid-locked-rclone-must-block' $false '/MIGRATEHYBRID' } finally { $lock.Dispose() }
if (!(Test-Path $hybrid)) { throw 'locked Hybrid was removed' }
Run-Setup $native 'hybrid-clean-migrate' $true '/MIGRATEHYBRID'
if ((Test-Path $hybrid) -or !(Test-Path $meta)) { throw 'hybrid registration remains or cache was removed' }
Check-Native
Write-Host 'PASS: native upgrade/reinstall, locked-target handling, dirty-cache retention, clean Hybrid migration'
