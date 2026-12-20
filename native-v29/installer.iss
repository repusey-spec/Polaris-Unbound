[Setup]
AppId=TinyFtpDrive.0.1
AppName=yongbongE
AppVersion=0.29.1
AppPublisher=yongbongE
DefaultDirName={autopf}\yongbongE
DefaultGroupName=yongbongE
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=yongbongE-Setup-v0.29.1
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
SetupLogging=yes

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

function OpenExistingFile(const Path: String; Access, Share: LongWord;
  Security: Integer; Creation, Flags: LongWord; Template: Integer): Integer;
  external 'CreateFileW@kernel32.dll stdcall';
function CloseFileHandle(Handle: Integer): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function FileUpgradeError(const Path: String): String;
var
  H, Code: Integer;
begin
  Result := '';
  if not FileExists(Path) then Exit;
  { OPEN_EXISTING, GENERIC_WRITE, share read/write/delete. No file modifications. }
  H := OpenExistingFile(Path, $40000000, 7, 0, 3, $80, 0);
  if H <> -1 then
  begin
    CloseFileHandle(H);
    Exit;
  end;
  Code := DLLGetLastError;
  Log('Cannot open target for upgrade: ' + Path + '; Win32=' + IntToStr(Code));
  Result := '다음 파일을 교체할 수 없습니다: ' + Path + #13#10 +
    'Windows 오류: ' + IntToStr(Code) + ' (' + SysErrorMessage(Code) + ')' + #13#10 +
    '전송 완료 후 해당 프로그램을 정상 종료하고 다시 시도하세요.';
end;

function WaitForFile(const Path: String): String;
begin
  repeat
    Result := FileUpgradeError(Path);
    if (Result = '') or WizardSilent then Exit;
    if MsgBox(Result, mbError, MB_RETRYCANCEL) <> IDRETRY then Exit;
  until False;
end;

function MigrationConsent(): Boolean;
var
  I: Integer;
begin
  Result := False;
  if WizardSilent then
  begin
    { Explicit administrator opt-in for unattended upgrades only. }
    for I := 1 to ParamCount do
      if CompareText(ParamStr(I), '/MIGRATEHYBRID') = 0 then Result := True;
    Exit;
  end;
  Result := MsgBox('기존 Hybrid를 자체 제거 프로그램으로 정리합니다.' + #13#10 +
    'NAS 전송이 모두 완료되었는지 확인하세요. 캐시 파일은 삭제하지 않습니다.',
    mbConfirmation, MB_YESNO) = IDYES;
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
  if CheckForMutexes('Local\yongbongE.SingleInstance') then
  begin
    Result := '용봉E가 실행 중입니다. NAS 전송 완료 후 트레이에서 종료하세요.';
    Exit;
  end;
  Result := WaitForFile(ExpandConstant('{app}\yongbongE.exe'));
  if Result <> '' then Exit;
  Result := WaitForFile(ExpandConstant('{app}\winfsp-msil.dll'));
  if Result <> '' then Exit;
  RootKey := HKLM64;
  if not RegKeyExists(RootKey, HybridKey) then RootKey := HKLM32;
  if not RegKeyExists(RootKey, HybridKey) then Exit;
  if DirtyMeta(ExpandConstant('{localappdata}\yongbongE\HybridCache')) then
  begin
    Result := 'Hybrid에 미전송 또는 확인 불가 캐시가 있습니다. NAS 전송을 완료하세요. 캐시는 삭제하지 않았습니다.';
    Exit;
  end;
  if (not RegQueryStringValue(RootKey, HybridKey, 'UninstallString', Uninst)) or
     (not RegQueryStringValue(RootKey, HybridKey, 'InstallLocation', Dir)) then
  begin Result := '기존 Hybrid 설치 등록 정보를 확인할 수 없습니다. 파일은 제거하지 않았습니다.'; Exit; end;
  Uninst := RemoveQuotes(Uninst);
  Expected := RemoveBackslashUnlessRoot(Dir);
  if (CompareText(ExtractFileDir(Uninst), Expected) <> 0) or
     (CompareText(ExtractFileName(Uninst), 'unins000.exe') <> 0) or
     (CompareText(ExtractFileName(Expected), 'yongbongE-Hybrid') <> 0) or
     (not FileExists(Uninst)) then
  begin Result := '기존 Hybrid 제거 프로그램의 경로를 확인할 수 없습니다. 파일은 제거하지 않았습니다.'; Exit; end;
  Result := WaitForFile(Expected + '\yongbongE.exe');
  if Result <> '' then Exit;
  Result := WaitForFile(Expected + '\rclone.exe');
  if Result <> '' then Exit;
  if not MigrationConsent() then
  begin Result := 'Hybrid 제거 동의가 없어 설치를 취소했습니다. 데이터는 보존했습니다.'; Exit; end;
  if CheckForMutexes('Local\yongbongE.SingleInstance') then
  begin Result := '용봉E가 다시 실행되었습니다. 종료 후 다시 시도하세요.'; Exit; end;
  Result := WaitForFile(Expected + '\rclone.exe');
  if Result <> '' then Exit;
  if not Exec(Uninst, '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES', Expected, SW_HIDE, ewWaitUntilTerminated, Code) then
  begin Result := '기존 Hybrid 제거 프로그램을 실행하지 못했습니다.'; Exit; end;
  if (Code <> 0) or RegKeyExists(RootKey, HybridKey) then
  begin Result := '기존 Hybrid 제거가 완료되지 않았습니다. 기존 설치와 캐시를 확인하세요.'; Exit; end;
end;
