; Inno Setup script: turns dist\Matinee into Matinee-Setup.exe
#ifndef MyVersion
  #define MyVersion "0.1.0"
#endif

[Setup]
AppId={{5E3BA409-EB60-49CC-B2FD-2FFF17B44998}
AppName=Matinee
AppVersion={#MyVersion}
AppPublisher=Matinee
DefaultDirName={autopf}\Matinee
DefaultGroupName=Matinee
UninstallDisplayIcon={app}\Matinee.exe
OutputDir=..\..\dist
OutputBaseFilename=Matinee-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "startup"; Description: "Start Matinee when I sign in to Windows"; Flags: unchecked

[Files]
Source: "..\..\dist\Matinee\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Matinee"; Filename: "{app}\Matinee.exe"
Name: "{group}\Uninstall Matinee"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Matinee"; Filename: "{app}\Matinee.exe"; Tasks: desktopicon
Name: "{commonstartup}\Matinee"; Filename: "{app}\Matinee.exe"; Parameters: "--no-browser"; Tasks: startup

[Run]
; Let phones on your home network reach the server (private networks only).
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Matinee"" dir=in action=allow program=""{app}\Matinee.exe"" enable=yes profile=private"; Flags: runhidden; StatusMsg: "Allowing Matinee on your home network..."
Filename: "{app}\Matinee.exe"; Description: "Start Matinee now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Matinee"""; Flags: runhidden; RunOnceId: "RemoveFirewallRule"
