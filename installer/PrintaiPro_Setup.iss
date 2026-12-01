; ============================================================================
; Instalador Oficial Windows (.exe) — Printaí Pro v1.0.0
; Criado e desenvolvido por Guilherme Pessoa (@pessgui)
; Copyright © 2026 Guilherme Pessoa. Todos os direitos reservados.
; ============================================================================

#define MyAppName "Printaí Pro"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Guilherme Pessoa (@pessgui)"
#define MyAppURL "https://instagram.com/pessgui"
#define MyAppExeName "PrintaiPro.exe"
#define MyAppCopyright "Copyright © 2026 Guilherme Pessoa (@pessgui). Todos os direitos reservados."

[Setup]
AppId={{9E5C2A41-6B4E-4A92-9A1F-82B41F90C5E1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
AppCopyright={#MyAppCopyright}

; Metadados oficiais PE do Instalador .exe (Propriedades -> Detalhes)
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=Instalador Oficial do Printaí Pro — Sistema de Impressão Térmica 58mm
VersionInfoCopyright={#MyAppCopyright}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

; Instalação limpa no perfil do usuário (sem exigir senha de Administrador)
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\PrintaiPro
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; Aparência moderna com logo oficial, créditos e licença durante a instalação
WizardStyle=modern
SetupIconFile=..\assets\app_icon.ico
WizardImageFile=..\assets\wizard_banner.bmp
WizardSmallImageFile=..\assets\wizard_small.bmp
LicenseFile=..\LICENSE.txt
InfoBeforeFile=..\SOBRE_E_CREDITOS.txt
UninstallDisplayIcon={app}\assets\app_icon.ico
UninstallDisplayName={#MyAppName} ({#MyAppVersion}) — Feito por Guilherme Pessoa

; Arquivo de saída pronto para compartilhar (ex.: Google Drive)
OutputDir=..
OutputBaseFilename=PrintaiPro_Setup_v1.0.0
Compression=lzma2/max
SolidCompression=yes
CloseApplications=force
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
WelcomeLabel1=Bem-vindo ao Instalador do Printaí Pro
WelcomeLabel2=Este assistente vai instalar o Printaí Pro v1.0.0 no seu computador.%n%nCriado e desenvolvido por Guilherme Pessoa (@pessgui)%nCopyright © 2026 Guilherme Pessoa. Todos os direitos reservados.%n%nClique em Avançar para ver os créditos e concluir a instalação.
FinishedHeadingLabel=Instalação do Printaí Pro concluída!
FinishedLabelNoIcons=O Printaí Pro foi instalado com sucesso.%n%nFeito por Guilherme Pessoa (@pessgui) — https://instagram.com/pessgui
FinishedLabel=O Printaí Pro foi instalado com sucesso no seu computador.%n%nFeito por Guilherme Pessoa (@pessgui) — https://instagram.com/pessgui%n%nClique em Concluir para abrir o programa agora.

[Tasks]
Name: "desktopicon"; Description: "Criar atalho do Printaí Pro na Área de Trabalho"; GroupDescription: "Atalhos:"; Flags: checkedonce
Name: "contextmenu"; Description: "Adicionar 'Imprimir com Printaí Pro' no botão direito (PDF, Word e Imagens)"; GroupDescription: "Integração com o Windows:"; Flags: checkedonce

[Files]
Source: "..\dist\PrintaiPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Printaí Pro"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"; Comment: "Printaí Pro — Feito por Guilherme Pessoa (@pessgui)"
Name: "{group}\Sobre e Créditos (Guilherme Pessoa)"; Filename: "{app}\SOBRE_E_CREDITOS.txt"
Name: "{group}\Licença e Direitos Autorais"; Filename: "{app}\LICENSE.txt"
Name: "{group}\Desinstalar Printaí Pro"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Printaí Pro"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"; Comment: "Printaí Pro — Feito por Guilherme Pessoa (@pessgui)"; Tasks: desktopicon

[Registry]
; Aplicativo registrado em "Abrir com" do Windows (HKCU — limpo na desinstalação)
Root: HKCU; Subkey: "Software\Classes\Applications\PrintaiPro.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Applications\PrintaiPro.exe\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Applications\PrintaiPro.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

; Menu de contexto "Imprimir com Printaí Pro" para PDF, DOCX, PNG, JPG, JPEG, WEBP e BMP
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\PrintaiPro"; ValueType: string; ValueName: ""; ValueData: "Imprimir com Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\PrintaiPro"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\PrintaiPro\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.docx\shell\PrintaiPro"; ValueType: string; ValueName: ""; ValueData: "Imprimir com Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.docx\shell\PrintaiPro"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.docx\shell\PrintaiPro\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\PrintaiPro"; ValueType: string; ValueName: ""; ValueData: "Imprimir com Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\PrintaiPro"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\PrintaiPro\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\PrintaiPro"; ValueType: string; ValueName: ""; ValueData: "Imprimir com Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\PrintaiPro"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\PrintaiPro\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\PrintaiPro"; ValueType: string; ValueName: ""; ValueData: "Imprimir com Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\PrintaiPro"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\PrintaiPro\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\PrintaiPro"; ValueType: string; ValueName: ""; ValueData: "Imprimir com Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\PrintaiPro"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\PrintaiPro\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\PrintaiPro"; ValueType: string; ValueName: ""; ValueData: "Imprimir com Printaí Pro"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\PrintaiPro"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\app_icon.ico"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\PrintaiPro\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir o Printaí Pro agora"; Flags: nowait postinstall skipifsilent
