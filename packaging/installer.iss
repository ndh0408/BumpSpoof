; Inno Setup script for BumpSpoof.
; Build the app first (packaging/dist/BumpSpoof), then compile this with Inno
; Setup 6.3+ (ISCC.exe packaging\installer.iss) to produce Output\BumpSpoof-Setup.exe.
; 6.3 is the floor, not 6.0: ArchitecturesAllowed=x64compatible below only exists
; from 6.3 onward — older compilers reject the value outright.

#define AppName "BumpSpoof"
; MUST match core/__init__.py:__version__ (the single source of truth; pyproject.toml
; reads it dynamically). Inno cannot import Python, so this copy is kept honest by
; tests/test_release_metadata.py, which fails CI on drift instead of shipping it.
#define AppVersion "2.1.0"
#define AppPublisher "BumpSpoof"
#define AppExe "BumpSpoof.exe"
; Named mutex that main.py holds for the lifetime of the GUI process. AppMutex below
; is only meaningful because the app actually creates it — keep the two strings equal.
#define AppMutexName "BumpSpoof.SingleInstance.Mutex"

[Setup]
; A real (random) GUID. The previous value contained U/M/P/S, which are not hex
; digits, so it was not a valid GUID at all. Never change this again: AppId is what
; ties an upgrade to the installed copy it replaces.
AppId={{15A25186-1E45-480D-8FC8-900DD34C427C}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
WizardStyle=modern
; The app genuinely does not need Administrator (README §2: the iOS tunnel runs in
; userspace). Inno defaults PrivilegesRequired to "admin", which would demand a UAC
; prompt for no reason, so ask for the lowest rights and let the user opt into an
; all-users install from the dialog. With "lowest", {autopf} resolves to
; {localappdata}\Programs and {group}/{autodesktop} to the per-user locations.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

; --- Upgrade / reinstall over a running copy ---------------------------------
; Without this, installing over a running BumpSpoof leaves half-replaced DLLs and
; a "files in use" reboot prompt. AppMutex makes setup and the uninstaller stop and
; ask the user to quit the app; CloseApplications lets Restart Manager close the
; leftovers (PyInstaller one-folder keeps .exe/.dll/.pyd locked while running).
AppMutex={#AppMutexName}
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll,*.pyd
; Don't relaunch automatically after the upgrade — [Run] below already offers that.
RestartApplications=no
; Stop two copies of the setup itself racing each other.
SetupMutex={#AppName}-Setup-15A25186-1E45-480D-8FC8-900DD34C427C

[Languages]
; Inno Setup ships no official Vietnamese .isl, and compiler:Default.isl is ENGLISH.
; This entry used to be labelled "vi" while loading that English file, which was
; simply a lie in the wizard's language list. The installer wizard is English; the
; app's own UI is Vietnamese. To make the wizard Vietnamese, drop a translated
; Vietnamese.isl into Inno's Languages\ folder and add it here.
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo lối tắt trên Desktop"; GroupDescription: "Lối tắt:"

[Files]
; The whole PyInstaller one-folder output.
Source: "dist\BumpSpoof\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Gỡ cài đặt {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Chạy {#AppName} ngay"; Flags: nowait postinstall skipifsilent

; User data (~/.bumpspoof) lives in the profile and is intentionally NOT removed
; on uninstall, so tours/favorites/device memory survive a reinstall.

[Code]
{ The web UI opens inside a WebView2 window; without the Evergreen runtime the
  app starts and shows no window at all. Win11 ships it preinstalled, but a
  debloated or LTSC machine may not — so detect, and offer the ~2 MB
  bootstrapper (which elevates itself; our installer stays PrivilegesRequired=
  lowest). Declining is allowed: files are already installed and the app's own
  doctor names exactly what is missing. }
const
  WebView2Guid = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2BootstrapperUrl = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703';

function WebView2Installed: Boolean;
var
  Version: String;
begin
  { The three places Microsoft records the Evergreen runtime: per-machine
    64-bit (WOW6432Node), per-machine 32-bit, per-user. "0.0.0.0" is an
    uninstall leftover, not a runnable runtime. }
  Result := (RegQueryStringValue(HKLM,
      'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\' + WebView2Guid,
      'pv', Version)
    or RegQueryStringValue(HKLM,
      'SOFTWARE\Microsoft\EdgeUpdate\Clients\' + WebView2Guid, 'pv', Version)
    or RegQueryStringValue(HKCU,
      'Software\Microsoft\EdgeUpdate\Clients\' + WebView2Guid, 'pv', Version))
    and (Version <> '') and (Version <> '0.0.0.0');
end;

procedure InstallWebView2;
var
  ResultCode: Integer;
begin
  try
    DownloadTemporaryFile(WebView2BootstrapperUrl,
      'MicrosoftEdgeWebView2Setup.exe', '', nil);
  except
    MsgBox('Không tải được bộ cài WebView2 (mất mạng?).' + #13#10
      + 'Cài thủ công tại: https://developer.microsoft.com/microsoft-edge/webview2/',
      mbError, MB_OK);
    Exit;
  end;
  if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebView2Setup.exe'),
      '/install', '', SW_SHOW, ewWaitUntilTerminated, ResultCode) then
    MsgBox('Không chạy được bộ cài WebView2 (mã ' + IntToStr(ResultCode) + ').',
      mbError, MB_OK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { ssPostInstall: files are on disk either way, so a declined or failed
    runtime install still leaves a complete, repairable installation. }
  if (CurStep = ssPostInstall) and (not WebView2Installed) then
  begin
    if MsgBox('BumpSpoof cần Microsoft WebView2 Runtime, máy này chưa có.'
        + #13#10 + 'Tải và cài ngay bây giờ? (~2 MB, cần mạng)',
        mbConfirmation, MB_YESNO) = IDYES then
      InstallWebView2;
  end;
end;
