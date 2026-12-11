@echo off
rem Abre o Google Chrome do coletor (perfil proprio, porta 9222) ja na pagina de login da Shopee.
rem Deixe esta janela aberta: o coletar.py se conecta a ela e usa o seu login.
set "PERFIL=%~dp0.perfil_navegador"
set "CH=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CH%" set "CH=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CH%" set "CH=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if not exist "%CH%" (
  echo Nao encontrei o Google Chrome instalado.
  pause
  exit /b 1
)
start "" "%CH%" --remote-debugging-port=9222 --user-data-dir="%PERFIL%" --no-first-run --no-default-browser-check https://shopee.com.br/buyer/login
