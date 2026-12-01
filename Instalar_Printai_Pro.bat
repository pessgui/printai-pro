@echo off
chcp 65001 >nul
title Instalador Printaí Pro — Feito por Guilherme Pessoa (@pessgui)
echo ================================================================
echo     INSTALADOR DO PRINTAÍ PRO (Windows Desktop)
echo     Feito por Guilherme Pessoa - @pessgui
echo ================================================================
echo.

set "SRC_DIR=%~dp0dist\PrintaiPro"
if not exist "%SRC_DIR%\PrintaiPro.exe" (
    echo [ERRO] Executavel nao encontrado em "%SRC_DIR%\PrintaiPro.exe".
    pause
    exit /b 1
)

set "INSTALL_DIR=%LOCALAPPDATA%\Programs\PrintaiPro"
echo [1/4] Copiando arquivos para "%INSTALL_DIR%"...
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
xcopy "%SRC_DIR%\*" "%INSTALL_DIR%\" /E /I /Y /Q >nul

echo [2/4] Criando atalhos na Area de Trabalho e no Menu Iniciar...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$Wsh = New-Object -ComObject WScript.Shell; " ^
  "$Exe = Join-Path $env:LOCALAPPDATA 'Programs\PrintaiPro\PrintaiPro.exe'; " ^
  "$Ico = Join-Path $env:LOCALAPPDATA 'Programs\PrintaiPro\assets\app_icon.ico'; " ^
  "foreach ($Dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { " ^
  "  $S = $Wsh.CreateShortcut((Join-Path $Dir 'Printaí Pro.lnk')); " ^
  "  $S.TargetPath = $Exe; " ^
  "  $S.WorkingDirectory = (Split-Path $Exe); " ^
  "  $S.IconLocation = $Ico; " ^
  "  $S.Description = 'Printaí Pro - Impressão Térmica Inteligente (@pessgui)'; " ^
  "  $S.Save() " ^
  "}"

echo [3/4] Registrando 'Imprimir com Printai Pro' no Botao Direito do Windows...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$Exe = Join-Path $env:LOCALAPPDATA 'Programs\PrintaiPro\PrintaiPro.exe'; " ^
  "$Ico = Join-Path $env:LOCALAPPDATA 'Programs\PrintaiPro\assets\app_icon.ico'; " ^
  "$Cmd = ('\"{0}\" \"%1\"' -f $Exe); " ^
  "New-Item -Path 'HKCU:\Software\Classes\Applications\PrintaiPro.exe\shell\open\command' -Force | Out-Null; " ^
  "Set-ItemProperty -Path 'HKCU:\Software\Classes\Applications\PrintaiPro.exe' -Name 'FriendlyAppName' -Value 'Printaí Pro'; " ^
  "New-Item -Path 'HKCU:\Software\Classes\Applications\PrintaiPro.exe\DefaultIcon' -Force | Out-Null; " ^
  "Set-ItemProperty -Path 'HKCU:\Software\Classes\Applications\PrintaiPro.exe\DefaultIcon' -Name '(default)' -Value $Ico; " ^
  "Set-ItemProperty -Path 'HKCU:\Software\Classes\Applications\PrintaiPro.exe\shell\open\command' -Name '(default)' -Value $Cmd; " ^
  "foreach ($ext in @('.pdf','.docx','.png','.jpg','.jpeg','.webp','.bmp')) { " ^
  "  $P = ('HKCU:\Software\Classes\SystemFileAssociations\{0}\shell\PrintaiPro' -f $ext); " ^
  "  New-Item -Path ($P + '\command') -Force | Out-Null; " ^
  "  Set-ItemProperty -Path $P -Name '(default)' -Value 'Imprimir com Printaí Pro'; " ^
  "  Set-ItemProperty -Path $P -Name 'Icon' -Value $Ico; " ^
  "  Set-ItemProperty -Path ($P + '\command') -Name '(default)' -Value $Cmd; " ^
  "}"

echo [4/4] Instalacao concluida com sucesso!
echo.
echo Atalho 'Printai Pro' criado na sua Area de Trabalho e Menu Iniciar!
echo Voce tambem ja pode clicar com o botao direito em qualquer PDF, DOCX ou Imagem!
echo.
start "" "%INSTALL_DIR%\PrintaiPro.exe"
pause
