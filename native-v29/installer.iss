[Setup]
AppId=TinyFtpDrive.0.1
AppName=yongbongE
AppVersion=0.29.0
AppPublisher=yongbongE
DefaultDirName={autopf}\yongbongE
DefaultGroupName=yongbongE
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=yongbongE-Setup-v0.29
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=yongbongE
CloseApplications=no
AppMutex=Local\yongbongE.SingleInstance
RestartApplications=no

[Files]
Source: "src\TinyFtpDrive\bin\Release\net48\yongbongE.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "src\TinyFtpDrive\bin\Release\net48\yongbongE.exe.config"; DestDir: "{app}"; Flags: ignoreversion
Source: "src\TinyFtpDrive\bin\Release\net48\winfsp-msil.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "winfsp-2.2.26215.msi"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Icons]
Name: "{group}\yongbongE"; Filename: "{app}\yongbongE.exe"

[Run]
Filename: "msiexec.exe"; Parameters: "/i ""{tmp}\winfsp-2.2.26215.msi"" /qn /norestart"; StatusMsg: "WinFsp 파일 시스템 드라이버 설치 중..."; Flags: waituntilterminated; Check: not WinFspInstalled
Filename: "{app}\yongbongE.exe"; Description: "yongbongE 실행"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
const
  HybridKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\yongbongE.Hybrid.027_is1';

function WinFspInstalled(): Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\drivers\winfsp-x64.sys'));
end;

function RunningYongbong(): Boolean;
var
  Locator, Service, Processes, Proc: Variant;
  I: Integer;
  ExeName, ExePath: String;
begin
  Result := True;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Processes := Service.ExecQuery('SELECT Name, ExecutablePath FROM Win32_Process WHERE Name = "yongbongE.exe" OR Name = "TinyFtpDrive.exe" OR Name = "rclone.exe"');
    for I := 0 to Processes.Count - 1 do
    begin
      Proc := Processes.ItemIndex(I);
      ExeName := Proc.Name;
      ExeName := Lowercase(ExeName);
      if ExeName <> 'rclone.exe' then Exit;
      try
        ExePath := Proc.ExecutablePath;
        ExePath := Lowercase(ExePath);
      except
        Exit;
      end;
      if (ExePath = '') or (Pos('\yongbonge-hybrid\', ExePath) > 0) then Exit;
    end;
    Result := False;
  except
    Log('Unable to verify whether old mount processes are stopped.');
  end;
end;

function DirtyMeta(const Dir: String): Boolean;
var
  FindRec: TFindRec;
  Data: AnsiString;
  S, P: String;
begin
  Result := False;
  if not DirExists(Dir) then Exit;
  if FindFirst(Dir + '\*', FindRec) then
  try
    repeat
      if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
      begin
        P := Dir + '\' + FindRec.Name;
        if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
        begin
          if DirtyMeta(P) then begin Result := True; Exit; end;
        end
        else if Pos('\vfsmeta\', Lowercase(P)) > 0 then
        begin
          if not LoadStringFromFile(P, Data) then begin Result := True; Exit; end;
          S := Lowercase(String(Data));
          StringChangeEx(S, ' ', '', True);
          StringChangeEx(S, #9, '', True);
          StringChangeEx(S, #13, '', True);
          StringChangeEx(S, #10, '', True);
          if (Pos('"dirty":true', S) > 0) or (Pos('"dirty":false', S) = 0) then
          begin Result := True; Exit; end;
        end;
      end;
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Uninst, Dir, Expected: String;
  Code: Integer;
  RootKey: Integer;
begin
  Result := '';
  if RunningYongbong() then
  begin
    Result := 'Close yongbongE and its FTP session normally after all NAS transfers finish. Then retry. No process will be forcibly terminated.';
    Exit;
  end;
  RootKey := HKLM64;
  if not RegKeyExists(RootKey, HybridKey) then RootKey := HKLM32;
  if not RegKeyExists(RootKey, HybridKey) then Exit;
  if DirtyMeta(ExpandConstant('{localappdata}\yongbongE\HybridCache')) then
  begin
    Result := 'Hybrid has pending or unreadable cache metadata. Complete NAS transfers before migration. The cache has not been deleted.';
    Exit;
  end;
  if (not RegQueryStringValue(RootKey, HybridKey, 'UninstallString', Uninst)) or
     (not RegQueryStringValue(RootKey, HybridKey, 'InstallLocation', Dir)) then
  begin Result := 'Cannot verify the old Hybrid registration. No files were removed.'; Exit; end;
  Uninst := RemoveQuotes(Uninst);
  Expected := RemoveBackslashUnlessRoot(Dir);
  if (CompareText(ExtractFileDir(Uninst), Expected) <> 0) or
     (CompareText(ExtractFileName(Uninst), 'unins000.exe') <> 0) or
     (CompareText(ExtractFileName(Expected), 'yongbongE-Hybrid') <> 0) or
     (not FileExists(Uninst)) then
  begin Result := 'Cannot verify the old Hybrid uninstaller. No files were removed.'; Exit; end;
  if WizardSilent then begin Result := 'Interactive Hybrid migration is required.'; Exit; end;
  if MsgBox('Remove the old Hybrid application using its own uninstaller? Confirm ALL NAS transfers have completed. Local cache files are not removed by this installer.', mbConfirmation, MB_YESNO) <> IDYES then
  begin Result := 'Migration cancelled. Existing data was not deleted.'; Exit; end;
  if RunningYongbong() then begin Result := 'Close the old application before migration.'; Exit; end;
  if not Exec(Uninst, '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES', Expected, SW_HIDE, ewWaitUntilTerminated, Code) then
  begin Result := 'Failed to start the old Hybrid uninstaller.'; Exit; end;
  if (Code <> 0) or RegKeyExists(RootKey, HybridKey) then
  begin Result := 'Old Hybrid could not be removed. Resolve this before installing the native upgrade.'; Exit; end;
end;
