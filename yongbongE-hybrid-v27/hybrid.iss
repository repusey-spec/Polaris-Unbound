[Setup]
AppId=yongbongE.Hybrid.027
AppName=yongbongE Hybrid
AppVersion=0.28.0
AppPublisher=yongbongE
DefaultDirName={autopf}\yongbongE-Hybrid
DefaultGroupName=yongbongE Hybrid
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=yongbongE-Setup-v0.28-HYBRID
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
RestartApplications=no
AppMutex=Local\yongbongE.SingleInstance
[Files]
Source: "..\src\TinyFtpDrive\bin\Release\net48\yongbongE.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\src\TinyFtpDrive\bin\Release\net48\yongbongE.exe.config"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\src\TinyFtpDrive\bin\Release\net48\winfsp-msil.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\rclone-dist\rclone-v1.76.1-windows-amd64\rclone.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\rclone-dist\rclone-v1.76.1-windows-amd64\*"; DestDir: "{app}\rclone-notices"; Excludes: "rclone.exe"; Flags: ignoreversion
Source: "..\winfsp-2.2.26215.msi"; DestDir: "{tmp}"; Flags: deleteafterinstall
[Icons]
Name: "{group}\yongbongE Hybrid"; Filename: "{app}\yongbongE.exe"
[Run]
Filename: "msiexec.exe"; Parameters: "/i ""{tmp}\winfsp-2.2.26215.msi"" /qn /norestart"; StatusMsg: "WinFsp 설치 중..."; Flags: waituntilterminated; Check: not WinFspInstalled
Filename: "{app}\yongbongE.exe"; Description: "yongbongE Hybrid 실행"; Flags: nowait postinstall skipifsilent runasoriginaluser
[Code]
function WinFspInstalled(): Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\drivers\winfsp-x64.sys'));
end;
