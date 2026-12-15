; ===========================================================================
; Better CPP Learner —— Inno Setup 安装脚本
;
; 用法：
;   ISCC.exe /DAppVersion=0.5.0 installer.iss
;
; 打的是一份 BCL 目录（PyInstaller 的 COLLECT 产物），
; 装完是一个单文件 setup.exe，双击就能装。
;
; 几个关键点：
;   - 装了 AppMutex，更新时能检测「程序正在跑」并等它退出
;   - 支持 /VERYSILENT 静默安装，更新器靠这个自动升级
;   - 卸载时只删程序目录，用户数据（%LOCALAPPDATA% 里）留着
; ===========================================================================

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#define AppName "Better CPP Learner"
#define AppNameEn "Better CPP Learner"
#define AppExe "BCL.exe"
#define Publisher "BQ"
#define RepoUrl "https://github.com/BQOvO/Better-CP-Learner"

[Setup]
; AppId 一旦发布就不能改，否则升级会当成两个不同的程序
AppId={{8F3A9C21-6B4D-4E7A-9C1F-2D5B8E4A7F30}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#Publisher}
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}
AppUpdatesURL={#RepoUrl}/releases

; 装到用户目录，不需要管理员权限。
; 好处是装完就能用，不会弹 UAC；代价是不能装进 Program Files。
DefaultDirName={localappdata}\Programs\{#AppNameEn}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

OutputDir=..\dist
OutputBaseFilename=BCL-{#AppVersion}-windows-x64-setup
SetupIconFile=..\app\resources\app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}

; 压缩。lzma2/max 最省体积，代价是编译慢一点
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4

WizardStyle=modern
ShowLanguageDialog=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; 安装程序自己的版本信息
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoCompany={#Publisher}
VersionInfoDescription={#AppName} installer

; 更新器要能识别「程序还在跑」，靠这个互斥名。
; 主程序里会创建同名 mutex（见 app 里的单例逻辑）。
AppMutex=BetterCPLearner-SingleInstance

[Languages]
Name: "cn"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
cn.CreateDesktopIcon=创建桌面快捷方式
cn.LaunchApp=立即启动Better CPP Learner
cn.NeedClose=Better CPP Learner正在运行，安装程序会先把它关掉。

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; 整个 PyInstaller 目录打进去
Source: "..\dist\BCL\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; \
    Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchApp}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 只清程序目录里的残留，用户数据在 %LOCALAPPDATA%\{AppNameEn} 不动
Type: filesandordirs; Name: "{app}\_internal"
; 这两个是安装期自己写出来的，不声明的话卸载会留下它们，
; 导致程序目录删不掉（Inno 只删它自己装的文件）
Type: files; Name: "{app}\version.txt"
Type: files; Name: "{app}\debug.log"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    { 装完把版本号写一份到安装目录，方便排查 }
    SaveStringToFile(
      ExpandConstant('{app}\version.txt'),
      '{#AppVersion}' + #13#10,
      False
    );
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  AppDir: String;
  ResCode: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    AppDir := ExpandConstant('{app}');

    { PyInstaller 的 _internal 目录有几百个文件，Inno 的 }
    { [UninstallDelete] 对深层子目录不一定删得干净，这里再强删一次。 }
    if DirExists(AppDir) then
      Exec(ExpandConstant('{cmd}'), '/c rmdir /s /q "' + AppDir + '"',
           '', SW_HIDE, ewWaitUntilTerminated, ResCode);
  end;
end;
