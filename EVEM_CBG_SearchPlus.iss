#define MyAppName "EVE藏宝阁检索工具"
#define MyAppVersion "3.0.5"
#define MyAppPublisher "SakikoTogawa0214"
#define MyAppExeName "EVEM_CBG_SearchPlus.exe"
#ifndef MyAppSourceDir
  #define MyAppSourceDir "dist\EVEM_CBG_SearchPlus"
#endif

[Setup]
AppId={{98B4DBCC-7571-4DE8-A8B2-52B05AE47046}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} V{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/SakikoTogawa0214/EVEM_CBG_SearchPlus
AppSupportURL=https://github.com/SakikoTogawa0214/EVEM_CBG_SearchPlus/issues
AppUpdatesURL=https://github.com/SakikoTogawa0214/EVEM_CBG_SearchPlus/releases
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist\installer
OutputBaseFilename=EVE_CBG_SearchPlus_v{#MyAppVersion}_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no
UsePreviousLanguage=no
LicenseFile={#MyAppSourceDir}\LICENSE.zh-CN.txt
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} 安装程序
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "chinesesimp"; MessagesFile: "installer\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加快捷方式："; Flags: unchecked

[Files]
Source: "{#MyAppSourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Earlier V3.0.2 packages accidentally included Poppler ICU. Remove these
; obsolete DLLs on upgrade so they cannot shadow Windows ICU in the fixed app.
Type: files; Name: "{app}\_internal\icuuc.dll"
Type: files; Name: "{app}\_internal\icudt78.dll"

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "启动 {#MyAppName}"; Flags: nowait postinstall skipifsilent
