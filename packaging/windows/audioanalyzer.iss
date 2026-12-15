; Inno Setup script: installer for Windows with "Open with" entries for WAV, FLAC, MP3, OGG.
; Built by the CI:  iscc /DMyAppVersion=<version> packaging\windows\audioanalyzer.iss   (after PyInstaller)
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
[Setup]
AppId={{6F2C1E64-8B1A-4C55-9C1E-3B7A2D4E9A10}
AppName=AudioAnalyzer
AppVersion={#MyAppVersion}
AppPublisher=Joerg Bitzer @ Jade University of Applied Sciences
AppPublisherURL=https://github.com/JoergBitzer/AudioAnalyzer
DefaultDirName={autopf}\AudioAnalyzer
DefaultGroupName=AudioAnalyzer
; per-user installation by default: no administrator rights needed in the lab
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist
OutputBaseFilename=AudioAnalyzer-{#MyAppVersion}-windows-setup
SetupIconFile=..\audioanalyzer.ico
UninstallDisplayIcon={app}\AudioAnalyzer.exe
Compression=lzma2
SolidCompression=yes
ChangesAssociations=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Files]
Source: "..\..\dist\AudioAnalyzer\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\AudioAnalyzer"; Filename: "{app}\AudioAnalyzer.exe"
Name: "{group}\{cm:UninstallProgram,AudioAnalyzer}"; Filename: "{uninstallexe}"

[Registry]
; ProgId and "Open with" entries (the user's default program for these files stays unchanged)
Root: HKA; Subkey: "Software\Classes\AudioAnalyzer.AudioFile"; ValueType: string; ValueData: "Audio file"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\AudioAnalyzer.AudioFile\DefaultIcon"; ValueType: string; ValueData: "{app}\AudioAnalyzer.exe,0"
Root: HKA; Subkey: "Software\Classes\AudioAnalyzer.AudioFile\shell\open\command"; ValueType: string; ValueData: """{app}\AudioAnalyzer.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: string; ValueName: "AudioAnalyzer.AudioFile"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: string; ValueName: "AudioAnalyzer.AudioFile"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: string; ValueName: "AudioAnalyzer.AudioFile"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: string; ValueName: "AudioAnalyzer.AudioFile"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\Applications\AudioAnalyzer.exe\SupportedTypes"; ValueType: string; ValueName: ".wav"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\AudioAnalyzer.exe\SupportedTypes"; ValueType: string; ValueName: ".flac"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\AudioAnalyzer.exe\SupportedTypes"; ValueType: string; ValueName: ".mp3"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\AudioAnalyzer.exe\SupportedTypes"; ValueType: string; ValueName: ".ogg"; ValueData: ""
