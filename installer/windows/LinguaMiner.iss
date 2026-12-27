; LinguaMiner-Setup.exe: the Windows installer, with Inno Setup.
;
; It carries the app code and uv inside. Python and the libraries are downloaded
; during the install, with the exact versions of uv.lock: that way it weighs
; little, and there is no need to hand out copies of what others publish
; (piper-tts and pyglossary are GPL). It installs for the user, without
; administrator permissions, and uses no Git, winget or PowerShell.
;
; installer/windows/build.ps1 compiles it. With BOM: without it Inno reads accents
; as ANSI.

#define AppName "LinguaMiner"
#define Repo "https://github.com/thecopybookhare-cmd/lingua-miner"
#define Mutex "LinguaMinerApp"
#ifndef AppVersion
  #error The version is missing: use build.ps1
#endif

[Setup]
; Never change: it is how Windows knows it is the same app on updating
AppId={{7C1E0B52-3B7E-4C55-9C0E-5A7A1D3B9F46}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName} (open source)
AppPublisherURL={#Repo}
AppSupportURL={#Repo}/issues
VersionInfoVersion={#AppVersion}
VersionInfoProductVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup
DefaultDirName={localappdata}\Programs\{#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
; This guard stops an administrator's installer from being led elsewhere by a link
; that a normal user made. This one is never an administrator's, and it passes to
; uv, which couldn't go through its own link to Python (os error 448).
; (build-parts.ps1 keeps it, to see whether turning it off bothers an antivirus)
#ifndef KeepGuard
#if Ver >= EncodeVer(6, 7, 0)
RedirectionGuard=no
#endif
#endif
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=no
SetupLogging=yes
ExtraDiskSpaceRequired=1300000000
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto
SetupIconFile=..\..\assets\AppIcon.ico
WizardImageFile=..\..\build\wizard.bmp
WizardSmallImageFile=..\..\build\wizard-small.bmp
UninstallDisplayIcon={app}\assets\AppIcon.ico
UninstallDisplayName={#AppName}
OutputDir=..\..\dist
OutputBaseFilename={#AppName}-Setup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "ca"; MessagesFile: "compiler:Languages\Catalan.isl"

[Messages]
en.WelcomeLabel2=This installs {#AppName} {#AppVersion} on your computer.%n%nIt downloads what it needs, so stay connected to the internet. It usually takes a few minutes and you don't have to do anything meanwhile.%n%nAfterwards it looks for a new version once a week. You can turn that off in Settings. What it sends, and when:%n{#Repo}/blob/main/docs/privacy.md
es.WelcomeLabel2=Se va a instalar {#AppName} {#AppVersion} en tu equipo.%n%nDescarga lo que necesita, así que mantén la conexión a internet. Suele tardar unos minutos y mientras tanto no tienes que hacer nada.%n%nDespués mira una vez por semana si hay una versión nueva. Puedes apagarlo en Ajustes. Qué envía y cuándo:%n{#Repo}/blob/main/docs/privacy.md
ca.WelcomeLabel2=S'instal·larà {#AppName} {#AppVersion} al teu equip.%n%nBaixa el que necessita, així que mantén la connexió a internet. Sol trigar uns minuts i mentrestant no has de fer res.%n%nDesprés mira un cop per setmana si hi ha una versió nova. Ho pots apagar a Configuració. Què envia i quan:%n{#Repo}/blob/main/docs/privacy.md
en.ClickNext=Click Install to begin.
es.ClickNext=Pulsa Instalar para empezar.
ca.ClickNext=Prem Instal·la per començar.
en.InstallingLabel=You can keep using your computer meanwhile.
es.InstallingLabel=Mientras tanto puedes seguir usando el equipo.
ca.InstallingLabel=Mentrestant pots continuar fent servir l'equip.
en.FinishedHeadingLabel=[name] is ready
es.FinishedHeadingLabel=[name] está lista
ca.FinishedHeadingLabel=[name] està a punt
en.FinishedLabel=To open it another day, use the icon on your desktop or in the Start menu.
es.FinishedLabel=Para abrirla otro día, usa el icono del escritorio o del menú Inicio.
ca.FinishedLabel=Per obrir-la un altre dia, fes servir la icona de l'escriptori o del menú Inici.
en.ClickFinish=Click Finish to close this installer.
es.ClickFinish=Pulsa Finalizar para cerrar este instalador.
ca.ClickFinish=Prem Finalitza per tancar aquest instal·lador.

[CustomMessages]
en.OpenNow=Open {#AppName} now
es.OpenNow=Abrir {#AppName} ahora
ca.OpenNow=Obrir {#AppName} ara
en.Downloading=Downloading what {#AppName} needs. This takes a few minutes.
es.Downloading=Descargando lo que {#AppName} necesita. Tarda unos minutos.
ca.Downloading=Baixant el que {#AppName} necessita. Triga uns minuts.
en.Checking=Checking that everything works. Almost done.
es.Checking=Comprobando que todo funciona. Ya casi está.
ca.Checking=Comprovant que tot funciona. Ja gairebé està.
en.CloseApp={#AppName} is open. Close its window and press OK.
es.CloseApp={#AppName} está abierta. Cierra su ventana y pulsa Aceptar.
ca.CloseApp={#AppName} està oberta. Tanca la seva finestra i prem D'acord.
en.Failed=The download didn't finish.%n%n%1%n%nCheck your internet connection and try again.
es.Failed=La descarga no terminó.%n%n%1%n%nComprueba la conexión a internet e inténtalo de nuevo.
ca.Failed=La baixada no s'ha acabat.%n%n%1%n%nComprova la connexió a internet i torna-ho a provar.
en.NotReadyTitle=Something is still missing
es.NotReadyTitle=Todavía falta algo
ca.NotReadyTitle=Encara falta alguna cosa
en.NotReady={#AppName} is not ready yet: the download didn't finish. Open this installer again when you have a connection; it continues where it left off.%n%nIf it keeps failing, tell us at {#Repo}/issues
es.NotReady={#AppName} aún no está lista: la descarga no terminó. Vuelve a abrir este instalador cuando tengas conexión; sigue donde se quedó.%n%nSi continúa fallando, cuéntanoslo en {#Repo}/issues
ca.NotReady={#AppName} encara no està a punt: la baixada no s'ha acabat. Torna a obrir aquest instal·lador quan tinguis connexió; continua on s'ha quedat.%n%nSi continua fallant, explica'ns-ho a {#Repo}/issues
en.DeleteData=Do you also want to delete your words, cards and videos, and the downloaded models?%n%nThis can't be undone. What you already sent to Anki stays in Anki.
es.DeleteData=¿Quieres borrar también tus palabras, tarjetas y vídeos, y los modelos descargados?%n%nNo se puede deshacer. Lo que ya enviaste a Anki se queda en Anki.
ca.DeleteData=Vols esborrar també les teves paraules, targetes i vídeos, i els models baixats?%n%nNo es pot desfer. El que ja has enviat a l'Anki es queda a l'Anki.

[InstallDelete]
; what a new version no longer brings must not stay half mixed with the new
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\static"

[Files]
Source: "..\..\build\stage\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m app.desktop"; WorkingDir: "{app}"; IconFilename: "{app}\assets\AppIcon.ico"; AppUserModelID: "app.linguaminer.desktop"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m app.desktop"; WorkingDir: "{app}"; IconFilename: "{app}\assets\AppIcon.ico"; AppUserModelID: "app.linguaminer.desktop"

[Run]
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m app.desktop"; WorkingDir: "{app}"; Description: "{cm:OpenNow}"; Flags: nowait postinstall; Check: Ready

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\uv-cache"
Type: filesandordirs; Name: "{app}\app"
Type: dirifempty; Name: "{app}"

[Code]
var
  Failed: Boolean;
  LastLine: String;

function SetEnv(Name, Value: String): Boolean;
  external 'SetEnvironmentVariableW@kernel32.dll stdcall';
function UnsetEnv(Name: String; Value: LongWord): Boolean;
  external 'SetEnvironmentVariableW@kernel32.dll stdcall';

function Ready: Boolean;
begin
  Result := not Failed;
end;

{ The app's files can't be changed while it is open. When it updates, the app
  itself starts this and closes: it gets a minute. }
function AppIsClosed: Boolean;
var
  Tries: Integer;
begin
  Tries := 0;
  if ExpandConstant('{param:UPDATE|0}') = '1' then
    while CheckForMutexes('{#Mutex}') and (Tries < 120) do begin
      Sleep(500);
      Tries := Tries + 1;
    end;
  Result := True;
  while Result and CheckForMutexes('{#Mutex}') do
    Result := SuppressibleMsgBox(CustomMessage('CloseApp'), mbError, MB_OKCANCEL, IDCANCEL) = IDOK;
end;

function InitializeSetup: Boolean;
begin
  Result := AppIsClosed;
end;

function InitializeUninstall: Boolean;
begin
  Result := AppIsClosed;
end;

procedure OnLine(const S: String; const Error, FirstLine: Boolean);
begin
  Log(S);
  if Trim(S) <> '' then begin
    LastLine := Trim(S);
    WizardForm.FilenameLabel.Caption := LastLine;
  end;
end;

function RunHidden(Exe, Params: String): Boolean;
var
  Code: Integer;
begin
  Result := False;
  try
    Result := ExecAndLogOutput(ExpandConstant(Exe), Params, ExpandConstant('{app}'),
      SW_SHOWNORMAL, ewWaitUntilTerminated, Code, @OnLine) and (Code = 0);
  except
    LastLine := GetExceptionMessage;
    Log(LastLine);
  end;
end;

{ Everything stays in the app's folder: no PATH, no registry, no other Python }
function DownloadEverything: Boolean;
begin
  SetEnv('UV_PYTHON_INSTALL_DIR', ExpandConstant('{app}\python'));
  SetEnv('UV_CACHE_DIR', ExpandConstant('{app}\uv-cache'));
  SetEnv('UV_PYTHON_PREFERENCE', 'only-managed');
  SetEnv('UV_PYTHON_INSTALL_REGISTRY', '0');
  SetEnv('UV_PYTHON_INSTALL_BIN', '0');
  SetEnv('UV_HTTP_TIMEOUT', '120');
  SetEnv('PYTHONUTF8', '1');
  WizardForm.StatusLabel.Caption := CustomMessage('Downloading');
  Result := RunHidden('{app}\uv.exe',
    'sync --frozen --inexact --no-dev --no-install-project --python 3.12 --no-progress');
  if Result then begin
    WizardForm.StatusLabel.Caption := CustomMessage('Checking');
    WizardForm.FilenameLabel.Caption := '';
    Result := RunHidden('{app}\.venv\Scripts\python.exe', '-c "from app.main import app"');
  end;
  UnsetEnv('UV_PYTHON_INSTALL_DIR', 0);
  UnsetEnv('UV_CACHE_DIR', 0);
  UnsetEnv('UV_PYTHON_PREFERENCE', 0);
  UnsetEnv('UV_PYTHON_INSTALL_REGISTRY', 0);
  UnsetEnv('UV_PYTHON_INSTALL_BIN', 0);
  UnsetEnv('UV_HTTP_TIMEOUT', 0);
  UnsetEnv('PYTHONUTF8', 0);
end;

{ With the files already copied: download Python and the libraries }
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then
    Exit;
  WizardForm.ProgressGauge.Style := npbstMarquee;
  Failed := not DownloadEverything;
  while Failed and (SuppressibleMsgBox(FmtMessage(CustomMessage('Failed'), [LastLine]),
      mbError, MB_RETRYCANCEL, IDCANCEL) = IDRETRY) do
    Failed := not DownloadEverything;
  if Failed then begin
    { no icons that open nothing; what was downloaded is kept, to go on later }
    DeleteFile(ExpandConstant('{userprograms}\{#AppName}.lnk'));
    DeleteFile(ExpandConstant('{userdesktop}\{#AppName}.lnk'));
  end else
    DelTree(ExpandConstant('{app}\uv-cache'), True, True, True);
  WizardForm.ProgressGauge.Style := npbstNormal;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpWelcome then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall)
  else if CurPageID = wpFinished then begin
    WizardForm.NextButton.Caption := SetupMessage(msgButtonFinish);
    if Failed then begin
      WizardForm.FinishedHeadingLabel.Caption := CustomMessage('NotReadyTitle');
      WizardForm.FinishedLabel.Caption := CustomMessage('NotReady');
    end;
  end;
end;

function GetCustomSetupExitCode: Integer;
begin
  Result := 0;
  if Failed then
    Result := 20;
end;

{ The models take gigabytes, but the words and the cards belong to the user:
  it asks, and without an answer they stay. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  Data := ExpandConstant('{userappdata}\{#AppName}');
  if DirExists(Data) and (SuppressibleMsgBox(CustomMessage('DeleteData'), mbConfirmation,
      MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES) then
    DelTree(Data, True, True, True);
end;
