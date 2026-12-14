; Inno Setup 6: instalador del hub de Checkpoint para Windows (modo nativo, sin Docker).
; Compilar (desde la raíz del repositorio, tras PyInstaller):
;   iscc /DAppVersion=2.5.0 packaging\windows\installer.iss
; Entrada: packaging\windows\dist\checkpoint\ (checkpoint.spec) y dist\checkpoint-client\ (checkpoint-client.spec). Salida: packaging\windows\Output\Checkpoint-Setup-<versión>.exe
;
; Instalación POR USUARIO (sin Administrador): así «Actualizar ahora» puede relanzar el instalador sin UAC y la Tarea
; Programada de autoarranque corre con el mismo usuario. Datos y .env en %APPDATA%\checkpoint (no se tocan al actualizar).
; Dos modos en un solo instalador: «Hub completo» (checkpoint.exe, dist\checkpoint\) y «Solo cliente»
; (checkpoint-client.exe, dist\checkpoint-client\, spec checkpoint-client.spec). El hub completo NO incluye el cliente. En
; Solo cliente se pide la URL del hub y, si se marca la casilla, se vincula (`checkpoint-client.exe link <url>`) y se
; registra el arranque al iniciar sesión (`checkpoint-client.exe install`). La instalación silenciosa es Hub completo, salvo
; con /MODE=client (ver abajo).
; Parámetros de instalación silenciosa (/VERYSILENT):
;   /NOLOGIN=1                 arranca sin usuario ni contraseña (solo 127.0.0.1)
;   /CPUSER=<usuario> /CPPASSWORD=<contraseña>   escribe esas credenciales
;   (sin ninguno: se conserva el .env existente; si no hay .env, arranca sin login en 127.0.0.1)
;   /MODE=client              instala «Solo cliente» (actualización del cliente desde el propio cliente): sin ventanas, copia
;                              los ficheros y añade {app} al PATH; NO vincula, NO registra el arranque, NO toca la
;                              configuración ni la vinculación existentes (%USERPROFILE%\.config\checkpoint-client, Credential
;                              Manager) ni el hub. Antes de copiar para la tarea Checkpoint-Client y mata checkpoint-client.exe; al acabar, si
;                              la tarea existe, la relanza (si no existe, no crea nada). Ignora /NOLOGIN, /CPUSER y /CPPASSWORD.
;                              Sin /MODE el silencioso es Hub completo, como siempre.
; Sin firma de código: SmartScreen avisará (ver el texto de bienvenida y la documentación).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6D1F3C52-7B7E-4C0B-9E5A-C4E0C8A1B2F7}
AppName=Checkpoint
AppVersion={#AppVersion}
AppPublisher=Checkpoint
DefaultDirName={localappdata}\Programs\Checkpoint
DefaultGroupName=Checkpoint
PrivilegesRequired=lowest
; Solo cliente añade {app} al PATH del usuario (HKCU\Environment): Windows avisa del cambio a las consolas NUEVAS.
ChangesEnvironment=yes
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=Checkpoint-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
UninstallDisplayName=Checkpoint
; Icono propio: del asistente (SetupIconFile), de «Aplicaciones instaladas» (UninstallDisplayIcon, el .exe lleva el mismo .ico) y de los accesos.
SetupIconFile=assets\checkpoint.ico
UninstallDisplayIcon={app}\checkpoint.exe
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
spanish.WelcomeLabel1=Instalar Checkpoint {#AppVersion}
english.WelcomeLabel1=Install Checkpoint {#AppVersion}
spanish.WelcomeLabel2=Este asistente instala el hub de Checkpoint en este equipo, sin Docker. Incluye el plugin para Steam Deck.%n%nEste instalador no está firmado. Windows puede mostrar «Windows protegió su PC»: pulsa «Más información» y luego «Ejecutar de todos modos».
english.WelcomeLabel2=This wizard installs the Checkpoint hub on this computer, without Docker. It includes the Steam Deck plugin.%n%nThis installer is not signed. Windows may show “Windows protected your PC”: click “More info”, then “Run anyway”.
spanish.FinishedLabel=Checkpoint está instalado y se abrirá en http://127.0.0.1:8088.
english.FinishedLabel=Checkpoint is installed and will open at http://127.0.0.1:8088.

[CustomMessages]
spanish.AccessTitle=Acceso a Checkpoint
english.AccessTitle=Checkpoint access
spanish.AccessText=Elige el usuario y la contraseña para entrar en la web.
english.AccessText=Choose the username and password to sign in to the web app.
spanish.User=Usuario
english.User=Username
spanish.Password=Contraseña
english.Password=Password
spanish.Repeat=Repetir contraseña
english.Repeat=Repeat password
spanish.Generate=Generar contraseña
english.Generate=Generate password
spanish.Generated=Contraseña generada: cópiala ahora, no se vuelve a mostrar.
english.Generated=Password generated: copy it now, it will not be shown again.
spanish.PwGenFailed=No se pudo generar una contraseña segura. Escríbela tú (mínimo 8 caracteres).
english.PwGenFailed=Could not generate a secure password. Please type one (minimum 8 characters).
spanish.PasswordShort=La contraseña debe tener al menos 8 caracteres.
english.PasswordShort=The password must be at least 8 characters long.
spanish.NoLogin=Arrancar sin usuario ni contraseña (solo en este equipo)
english.NoLogin=Start without username or password (this computer only)
spanish.NoLoginHelp=Solo se podrá abrir desde este equipo (127.0.0.1). Cualquier persona con acceso a este equipo podrá entrar.
english.NoLoginHelp=It can only be opened from this computer (127.0.0.1). Anyone with access to this computer will be able to sign in.
spanish.NeedUser=Escribe un usuario.
english.NeedUser=Enter a username.
spanish.NeedPassword=La contraseña no puede estar vacía.
english.NeedPassword=The password cannot be empty.
spanish.Mismatch=Las contraseñas no coinciden.
english.Mismatch=The passwords do not match.
spanish.OpenNow=Abrir Checkpoint ahora
english.OpenNow=Open Checkpoint now
spanish.ModeTitle=Tipo de instalación
english.ModeTitle=Installation type
spanish.ModeText=¿Qué quieres instalar en este equipo?
english.ModeText=What do you want to install on this computer?
spanish.ModeHub=Hub completo (servidor de Checkpoint)
english.ModeHub=Full hub (Checkpoint server)
spanish.ModeClient=Solo cliente (sincroniza con un hub que ya tienes)
english.ModeClient=Client only (syncs with a hub you already have)
spanish.HubUrlTitle=Hub de Checkpoint
english.HubUrlTitle=Checkpoint hub
spanish.HubUrlText=Escribe la dirección del hub al que se conectará este equipo.
english.HubUrlText=Enter the address of the hub this computer will connect to.
spanish.HubUrlLabel=URL del hub (por ejemplo, http://192.168.1.10:8088)
english.HubUrlLabel=Hub URL (for example, http://192.168.1.10:8088)
spanish.NeedHubUrl=Escribe la URL del hub.
english.NeedHubUrl=Enter the hub URL.
spanish.BadHubUrl=La URL debe empezar por http:// o https://.
english.BadHubUrl=The URL must start with http:// or https://.
spanish.HubUnreachable=No se encontró un hub de Checkpoint en %1. Revisa la IP y el puerto (por defecto 8088) y que el hub esté encendido.%n%n¿Continuar de todos modos?
english.HubUnreachable=No Checkpoint hub was found at %1. Check the IP and port (8088 by default) and that the hub is running.%n%nContinue anyway?
spanish.LinkNow=Vincular este equipo con el hub ahora
english.LinkNow=Link this computer to the hub now
spanish.LinkHint=Se abrirá una ventana: acepta la vinculación en la web del hub.
english.LinkHint=A window will open: accept the link in the hub's web app.
spanish.ClientFinished=El cliente de Checkpoint está instalado y arrancará al iniciar sesión.
english.ClientFinished=The Checkpoint client is installed and will start when you sign in.
spanish.ClientFinishedNotLinked=El cliente de Checkpoint está instalado. Para vincular este equipo con el hub, ejecuta «checkpoint-client link <URL del hub>».
english.ClientFinishedNotLinked=The Checkpoint client is installed. To link this computer to the hub, run “checkpoint-client link <hub URL>”.
spanish.ClientPathNote=Para usar «checkpoint-client» en la consola, abre una consola NUEVA (PowerShell o cmd): las que ya estaban abiertas no ven el cambio.
english.ClientPathNote=To use “checkpoint-client” in the console, open a NEW console (PowerShell or cmd): consoles that were already open will not see the change.
spanish.LinkFailed=No se pudo vincular con el hub. Puedes hacerlo más tarde con «checkpoint-client link».
english.LinkFailed=Could not link to the hub. You can do it later with “checkpoint-client link”.
spanish.DeleteClientData=¿Borrar también la configuración del cliente de %USERPROFILE%\.config\checkpoint-client?
english.DeleteClientData=Also delete the client configuration from %USERPROFILE%\.config\checkpoint-client?
spanish.DeleteData=¿Borrar también tus datos (configuración y versiones de saves) de %APPDATA%\checkpoint?
english.DeleteData=Also delete your data (configuration and save versions) from %APPDATA%\checkpoint?

[Files]
Source: "dist\checkpoint\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Check: not ClientMode
Source: "dist\checkpoint-client\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Check: ClientMode

[Icons]
Name: "{group}\Checkpoint"; Filename: "{app}\checkpoint.exe"; Parameters: "--open"; IconFilename: "{app}\checkpoint.exe"; Check: not ClientMode
Name: "{group}\Detener Checkpoint"; Filename: "{sys}\taskkill.exe"; Parameters: "/IM checkpoint.exe /F"; IconFilename: "{app}\checkpoint.exe"; Flags: runminimized; Check: not ClientMode

[Run]
Filename: "{app}\checkpoint.exe"; Parameters: "--open"; Description: "{cm:OpenNow}"; Flags: nowait postinstall skipifsilent; Check: not ClientMode
; Instalación silenciosa (actualización con un clic): vuelve a arrancar el hub sin abrir el navegador. No en Solo cliente.
Filename: "{app}\checkpoint.exe"; Flags: nowait runhidden; Check: WizardSilent and not ClientMode

[UninstallRun]
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN Checkpoint /F"; Flags: runhidden; RunOnceId: "DelTask"
Filename: "{sys}\taskkill.exe"; Parameters: "/IM checkpoint.exe /F"; Flags: runhidden; RunOnceId: "KillHub"
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN Checkpoint-Client /F"; Flags: runhidden; RunOnceId: "DelClientTask"
Filename: "{sys}\taskkill.exe"; Parameters: "/IM checkpoint-client.exe /F"; Flags: runhidden; RunOnceId: "KillClient"

[Code]
const
  PwAlphabet = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789';

var
  ModePage: TInputOptionWizardPage;
  HubUrlPage: TWizardPage;
  HubUrlEdit: TNewEdit;
  ClientReady: Boolean;  { el cliente quedó vinculado y con su arranque registrado: solo entonces se muestra ClientFinished }
  ClientInstalled, HubInstalled: Boolean;  { qué había instalado al desinstalar (se mira antes de borrar los ficheros) }
  LinkCheck: TNewCheckBox;
  AccessPage: TWizardPage;
  UserEdit: TNewEdit;
  PassEdit, Pass2Edit: TPasswordEdit;
  GenButton: TNewButton;
  GenLabel: TNewStaticText;
  NoLoginCheck: TNewCheckBox;
  HelpLabel: TNewStaticText;

{ Solo cliente: con asistente, lo elegido en la página de tipo; en silencioso, solo con /MODE=client (sin él, la
  instalación silenciosa, la de «Actualizar ahora», es Hub completo). }
function ClientMode: Boolean;
begin
  if WizardSilent() then Result := CompareText(ExpandConstant('{param:MODE|}'), 'client') = 0
  else Result := ModePage.SelectedValueIndex = 1;
end;

{ La URL llega a checkpoint-client.exe como argumento (Exec, sin shell): aun así solo se admite http(s):// sin espacios,
  comillas ni caracteres de control. }
function ValidHubUrl(url: String): Boolean;
var
  i: Integer;
  low: String;
begin
  Result := False;
  low := LowerCase(url);
  if not ((Pos('http://', low) = 1) or (Pos('https://', low) = 1)) then Exit;
  for i := 1 to Length(url) do
    if (url[i] <= ' ') or (url[i] = '"') then Exit;
  Result := True;
end;

{ Comprueba que la URL es de verdad un hub de Checkpoint: GET <url>/api/session (público) debe dar 200 y un JSON con
  "noLogin". Cualquier excepción (DNS, rechazo, tiempo agotado, certificado) cuenta como fallo; ~5 s como máximo. }
function HubReachable(url: String): Boolean;
var
  Req: Variant;
  base, body: String;
begin
  Result := False;
  base := url;
  while (base <> '') and (base[Length(base)] = '/') do Delete(base, Length(base), 1);
  WizardForm.Cursor := crHourGlass;
  try
    try
      Req := CreateOleObject('WinHttp.WinHttpRequest.5.1');
      Req.SetTimeouts(1000, 1500, 1000, 1500);
      Req.Open('GET', base + '/api/session', False);
      Req.Send();
      body := Req.ResponseText;
      Result := (Req.Status = 200) and (Pos('"noLogin"', body) > 0);
    except
      Result := False;
    end;
  finally
    WizardForm.Cursor := crDefault;
  end;
end;

{ Vincula (proceso largo e interactivo, con consola visible; --pause-on-error la deja abierta si falla para ver el motivo y
  --no-install evita su pregunta del arranque, que se instala aquí) y registra el arranque al iniciar sesión. `install` exige una
  vinculación y sin lanzar el cliente no se sabe si el equipo ya estaba vinculado: solo se ejecuta tras un `link` con
  código 0. Con la casilla desmarcada, o si `link` falla o se cancela, no se registra nada y se deja el texto final por
  defecto (si falla se avisa con LinkFailed). Devuelve True solo si el cliente queda vinculado y con arranque. }
function LinkClient: Boolean;
var
  exe, url: String;
  rc: Integer;
begin
  Result := False;
  url := Trim(HubUrlEdit.Text);
  if (not LinkCheck.Checked) or (not ValidHubUrl(url)) then Exit;
  exe := ExpandConstant('{app}\checkpoint-client.exe');
  if (not Exec(exe, 'link --no-install --pause-on-error "' + url + '"', ExpandConstant('{app}'), SW_SHOW, ewWaitUntilTerminated, rc)) or (rc <> 0) then
  begin
    MsgBox(CustomMessage('LinkFailed'), mbError, MB_OK);
    Exit;
  end;
  Result := Exec(exe, 'install', ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, rc) and (rc = 0);
end;

{ ¿Son la misma carpeta dos entradas del PATH? Sin mayúsculas y con o sin «\» final. }
function PathEntryEquals(a, b: String): Boolean;
begin
  Result := CompareText(RemoveBackslashUnlessRoot(Trim(a)), RemoveBackslashUnlessRoot(Trim(b))) = 0;
end;

{ ¿Está dir en el PATH (lista separada por «;»)? Se compara entrada a entrada, no por subcadena. }
function PathHasDir(path, dir: String): Boolean;
var
  rest: String;
  p: Integer;
begin
  Result := False;
  rest := path;
  while True do
  begin
    p := Pos(';', rest);
    if p = 0 then
    begin
      Result := PathEntryEquals(rest, dir);
      Exit;
    end;
    if PathEntryEquals(Copy(rest, 1, p - 1), dir) then
    begin
      Result := True;
      Exit;
    end;
    rest := Copy(rest, p + 1, Length(rest));
  end;
end;

{ Añade dir al PATH del USUARIO (HKCU, nunca el del sistema: la instalación es sin Administrador). Idempotente. El valor
  se lee sin expandir y se reescribe como REG_EXPAND_SZ, así se conservan variables como %USERPROFILE%. Si no existe, se crea. }
procedure AddToUserPath(dir: String);
var
  cur: String;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', cur) then cur := '';
  if PathHasDir(cur, dir) then Exit;
  if (cur <> '') and (cur[Length(cur)] <> ';') then cur := cur + ';';
  RegWriteExpandStringValue(HKCU, 'Environment', 'Path', cur + dir);
end;

{ Quita SOLO la entrada dir del PATH del usuario y deja el resto tal cual. Si el valor queda vacío, se deja vacío (no se borra). }
procedure RemoveFromUserPath(dir: String);
var
  cur, rest, item, res: String;
  p: Integer;
  found, last, first: Boolean;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', cur) then Exit;
  rest := cur;
  res := '';
  found := False;
  first := True;
  repeat
    p := Pos(';', rest);
    last := p = 0;
    if last then
    begin
      item := rest;
      rest := '';
    end else
    begin
      item := Copy(rest, 1, p - 1);
      rest := Copy(rest, p + 1, Length(rest));
    end;
    if PathEntryEquals(item, dir) then found := True
    else
    begin
      if not first then res := res + ';';
      res := res + item;
      first := False;
    end;
  until last;
  if found then RegWriteExpandStringValue(HKCU, 'Environment', 'Path', res);
end;

function EnvPath: String;
begin
  Result := ExpandConstant('{userappdata}\checkpoint\.env');
end;

procedure UpdateAccessControls;
var
  login: Boolean;
begin
  login := not NoLoginCheck.Checked;
  UserEdit.Enabled := login;
  PassEdit.Enabled := login;
  Pass2Edit.Enabled := login;
  GenButton.Enabled := login;
end;

procedure NoLoginClick(Sender: TObject);
begin
  UpdateAccessControls;
end;

{ Contraseña aleatoria de 24 caracteres con el generador criptográfico de Windows (PowerShell 5.1 y 7), sin sesgo de
  módulo: se descartan los bytes >= al mayor múltiplo de Length(PwAlphabet) por debajo de 256. Si PowerShell falla o
  devuelve algo inválido devuelve '' (sin plan B débil): el asistente avisa y el usuario escribe la contraseña. }
function NewPassword: String;
var
  tmp, cmd: String;
  rc, n, lim: Integer;
  lines: TArrayOfString;
begin
  Result := '';
  tmp := ExpandConstant('{tmp}\pw.txt');
  n := Length(PwAlphabet);
  lim := 256 - (256 mod n);
  { Sin % ni comillas dobles dentro de la orden: cmd.exe las interpretaría. }
  cmd := '/C powershell.exe -NoProfile -Command "$a=''' + PwAlphabet + ''';' +
         '$r=[System.Security.Cryptography.RandomNumberGenerator]::Create();$b=New-Object byte[] 1;$s='''';' +
         'while($s.Length -lt 24){$r.GetBytes($b);if($b[0] -lt ' + IntToStr(lim) + '){$s+=$a[$b[0]-' + IntToStr(n) +
         '*[math]::Floor($b[0]/' + IntToStr(n) + ')]}};$r.Dispose();Write-Output $s" > "' + tmp + '"';
  if Exec(ExpandConstant('{cmd}'), cmd, '', SW_HIDE, ewWaitUntilTerminated, rc) and (rc = 0) then
    if LoadStringsFromFile(tmp, lines) and (GetArrayLength(lines) > 0) then
      Result := Trim(lines[0]);
  DeleteFile(tmp);
  if Length(Result) <> 24 then
    Result := '';
end;

procedure GenerateClick(Sender: TObject);
var
  pw: String;
begin
  pw := NewPassword;
  PassEdit.Text := pw;
  Pass2Edit.Text := pw;
  if pw = '' then
  begin
    GenLabel.Caption := '';
    PassEdit.Password := True;
    MsgBox(CustomMessage('PwGenFailed'), mbError, MB_OK);
    Exit;
  end;
  GenLabel.Caption := CustomMessage('Generated');
  { La contraseña se muestra en claro un momento para poder copiarla. }
  PassEdit.Password := False;
end;

procedure InitializeWizard;
var
  y: Integer;
  Lbl: TNewStaticText;
begin
  ModePage := CreateInputOptionPage(wpWelcome, CustomMessage('ModeTitle'), CustomMessage('ModeText'), '', True, False);
  ModePage.Add(CustomMessage('ModeHub'));
  ModePage.Add(CustomMessage('ModeClient'));
  ModePage.SelectedValueIndex := 0;
  AccessPage := CreateCustomPage(ModePage.ID, CustomMessage('AccessTitle'), CustomMessage('AccessText'));
  y := 0;
  Lbl := TNewStaticText.Create(AccessPage);
  Lbl.Parent := AccessPage.Surface; Lbl.Caption := CustomMessage('User'); Lbl.Top := y; Lbl.Left := 0;
  UserEdit := TNewEdit.Create(AccessPage);
  UserEdit.Parent := AccessPage.Surface;
  UserEdit.Top := y + ScaleY(16); UserEdit.Width := AccessPage.SurfaceWidth div 2; UserEdit.Text := 'checkpoint';
  y := y + ScaleY(48);
  Lbl := TNewStaticText.Create(AccessPage);
  Lbl.Parent := AccessPage.Surface; Lbl.Caption := CustomMessage('Password'); Lbl.Top := y; Lbl.Left := 0;
  PassEdit := TPasswordEdit.Create(AccessPage);
  PassEdit.Parent := AccessPage.Surface;
  PassEdit.Top := y + ScaleY(16); PassEdit.Width := AccessPage.SurfaceWidth div 2;
  PassEdit.MaxLength := 72;  { el hub trunca la contraseña a 72 bytes (bcrypt) }
  GenButton := TNewButton.Create(AccessPage);
  GenButton.Parent := AccessPage.Surface;
  GenButton.Caption := CustomMessage('Generate');
  GenButton.Left := PassEdit.Width + ScaleX(8); GenButton.Top := PassEdit.Top - ScaleY(2);
  GenButton.Width := ScaleX(140); GenButton.Height := ScaleY(23);
  GenButton.OnClick := @GenerateClick;
  y := y + ScaleY(48);
  Lbl := TNewStaticText.Create(AccessPage);
  Lbl.Parent := AccessPage.Surface; Lbl.Caption := CustomMessage('Repeat'); Lbl.Top := y; Lbl.Left := 0;
  Pass2Edit := TPasswordEdit.Create(AccessPage);
  Pass2Edit.Parent := AccessPage.Surface;
  Pass2Edit.Top := y + ScaleY(16); Pass2Edit.Width := AccessPage.SurfaceWidth div 2;
  Pass2Edit.MaxLength := 72;
  GenLabel := TNewStaticText.Create(AccessPage);
  GenLabel.Parent := AccessPage.Surface;
  GenLabel.Top := Pass2Edit.Top + ScaleY(28); GenLabel.Left := 0; GenLabel.Caption := '';
  y := y + ScaleY(80);
  NoLoginCheck := TNewCheckBox.Create(AccessPage);
  NoLoginCheck.Parent := AccessPage.Surface;
  NoLoginCheck.Top := y; NoLoginCheck.Width := AccessPage.SurfaceWidth;
  NoLoginCheck.Caption := CustomMessage('NoLogin');
  NoLoginCheck.OnClick := @NoLoginClick;
  HelpLabel := TNewStaticText.Create(AccessPage);
  HelpLabel.Parent := AccessPage.Surface;
  HelpLabel.Top := y + ScaleY(22); HelpLabel.Left := ScaleX(18); HelpLabel.Width := AccessPage.SurfaceWidth - ScaleX(18);
  HelpLabel.AutoSize := False; HelpLabel.WordWrap := True; HelpLabel.Height := ScaleY(34);
  HelpLabel.Caption := CustomMessage('NoLoginHelp');
  UpdateAccessControls;

  HubUrlPage := CreateCustomPage(AccessPage.ID, CustomMessage('HubUrlTitle'), CustomMessage('HubUrlText'));
  Lbl := TNewStaticText.Create(HubUrlPage);
  Lbl.Parent := HubUrlPage.Surface; Lbl.Caption := CustomMessage('HubUrlLabel'); Lbl.Top := 0; Lbl.Left := 0;
  HubUrlEdit := TNewEdit.Create(HubUrlPage);
  HubUrlEdit.Parent := HubUrlPage.Surface;
  HubUrlEdit.Top := ScaleY(16); HubUrlEdit.Width := HubUrlPage.SurfaceWidth;
  LinkCheck := TNewCheckBox.Create(HubUrlPage);
  LinkCheck.Parent := HubUrlPage.Surface;
  LinkCheck.Top := ScaleY(64); LinkCheck.Width := HubUrlPage.SurfaceWidth;
  LinkCheck.Caption := CustomMessage('LinkNow'); LinkCheck.Checked := True;
  Lbl := TNewStaticText.Create(HubUrlPage);
  Lbl.Parent := HubUrlPage.Surface; Lbl.Caption := CustomMessage('LinkHint'); Lbl.Top := ScaleY(86); Lbl.Left := ScaleX(18);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  { En silencioso no hay asistente (Hub completo, o Solo cliente con /MODE=client; ver CurStepChanged). }
  Result := False;
  if PageID = ModePage.ID then Result := WizardSilent()
  else if PageID = AccessPage.ID then Result := WizardSilent() or ClientMode()
  else if PageID = HubUrlPage.ID then Result := WizardSilent() or (not ClientMode());
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and ClientMode() then
  begin
    { Sin vinculación el texto por defecto (hub en 127.0.0.1:8088) sería falso en modo cliente. }
    if ClientReady then WizardForm.FinishedLabel.Caption := CustomMessage('ClientFinished')
    else WizardForm.FinishedLabel.Caption := CustomMessage('ClientFinishedNotLinked');
    { Con o sin vinculación: el PATH solo lo ven las consolas que se abran después. }
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('ClientPathNote');
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = HubUrlPage.ID then
  begin
    if Trim(HubUrlEdit.Text) = '' then begin MsgBox(CustomMessage('NeedHubUrl'), mbError, MB_OK); Result := False; Exit; end;
    if not ValidHubUrl(Trim(HubUrlEdit.Text)) then begin MsgBox(CustomMessage('BadHubUrl'), mbError, MB_OK); Result := False; Exit; end;
    if not HubReachable(Trim(HubUrlEdit.Text)) then
      if MsgBox(FmtMessage(CustomMessage('HubUnreachable'), [Trim(HubUrlEdit.Text)]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDNO then
      begin Result := False; Exit; end;
  end;
  if CurPageID = AccessPage.ID then
  begin
    if NoLoginCheck.Checked then Exit;
    if Trim(UserEdit.Text) = '' then begin MsgBox(CustomMessage('NeedUser'), mbError, MB_OK); Result := False; Exit; end;
    if PassEdit.Text = '' then begin MsgBox(CustomMessage('NeedPassword'), mbError, MB_OK); Result := False; Exit; end;
    if Length(PassEdit.Text) < 8 then begin MsgBox(CustomMessage('PasswordShort'), mbError, MB_OK); Result := False; Exit; end;
    if PassEdit.Text <> Pass2Edit.Text then begin MsgBox(CustomMessage('Mismatch'), mbError, MB_OK); Result := False; Exit; end;
  end;
end;

{ Valor entre comillas dobles: launcher.py las quita; así una contraseña con # o comillas se conserva tal cual. }
function EnvLine(key, value: String): String;
begin
  Result := key + '="' + value + '"';
end;

procedure WriteEnv(user, password: String);
var
  lines: TArrayOfString;
begin
  ForceDirectories(ExtractFileDir(EnvPath));
  if user = '' then
  begin
    SetArrayLength(lines, 1);
    lines[0] := '# Checkpoint sin usuario ni contraseña: solo se puede abrir desde este equipo (127.0.0.1).';
  end else
  begin
    SetArrayLength(lines, 3);
    lines[0] := '# Credenciales de Checkpoint (en claro). Bórralas para arrancar sin login en 127.0.0.1.';
    lines[1] := EnvLine('CHECKPOINT_USER', user);
    lines[2] := EnvLine('CHECKPOINT_PASSWORD', password);
  end;
  SaveStringsToUTF8File(EnvPath, lines, False);
end;

{ Actualización silenciosa del cliente: el vigilante (tarea Checkpoint-Client) o un proceso suelto mantienen
  checkpoint-client.exe abierto. Se paran antes de copiar; si no existen, los errores se ignoran. }
procedure StopClientSilently;
var
  rc: Integer;
begin
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN Checkpoint-Client', '', SW_HIDE, ewWaitUntilTerminated, rc);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM checkpoint-client.exe /F', '', SW_HIDE, ewWaitUntilTerminated, rc);
end;

{ Relanza el vigilante solo si la tarea ya existe (cliente vinculado con arranque registrado); nunca la crea. }
procedure RestartClientTask;
var
  rc: Integer;
begin
  if Exec(ExpandConstant('{sys}\schtasks.exe'), '/Query /TN Checkpoint-Client', '', SW_HIDE, ewWaitUntilTerminated, rc) and (rc = 0) then
    Exec(ExpandConstant('{sys}\schtasks.exe'), '/Run /TN Checkpoint-Client', '', SW_HIDE, ewWaitUntilTerminated, rc);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssInstall) and WizardSilent() and ClientMode() then StopClientSilently;
  if CurStep <> ssPostInstall then Exit;
  if ClientMode() then
  begin
    AddToUserPath(ExpandConstant('{app}'));  { idempotente: no duplica la entrada al reinstalar }
    { En silencioso (actualización) la vinculación y el arranque ya existen: no se vincula ni se registra nada. }
    if WizardSilent() then RestartClientTask
    else ClientReady := LinkClient;
    Exit;
  end;
  if WizardSilent() then
  begin
    if ExpandConstant('{param:NOLOGIN|0}') = '1' then
      WriteEnv('', '')
    else if ExpandConstant('{param:CPUSER|}') <> '' then
      WriteEnv(ExpandConstant('{param:CPUSER}'), ExpandConstant('{param:CPPASSWORD|}'))
    else if not FileExists(EnvPath) then
      WriteEnv('', '');
  end else
  begin
    if NoLoginCheck.Checked then WriteEnv('', '')
    else WriteEnv(Trim(UserEdit.Text), PassEdit.Text);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  rc: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    { Antes de que se borren los ficheros: qué había instalado y, si es el cliente, desvincular (borra la clave del
      Credential Manager). Sin shell y oculto; si no estaba vinculado `unlink` falla y no pasa nada. }
    HubInstalled := FileExists(ExpandConstant('{app}\checkpoint.exe'));
    ClientInstalled := FileExists(ExpandConstant('{app}\checkpoint-client.exe'));
    if ClientInstalled then
      Exec(ExpandConstant('{app}\checkpoint-client.exe'), 'unlink', ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, rc);
    if ClientInstalled then
      RemoveFromUserPath(ExpandConstant('{app}'));
  end;
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent()) then
  begin
    if HubInstalled then
      if MsgBox(CustomMessage('DeleteData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(ExpandConstant('{userappdata}\checkpoint'), True, True, True);
    if ClientInstalled then
      if MsgBox(CustomMessage('DeleteClientData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(ExpandConstant('{%USERPROFILE}\.config\checkpoint-client'), True, True, True);
  end;
end;
