; Instalador de AppGiroscopio para Windows (Inno Setup 6).
;
;   ISCC.exe /DVersion=1.0.0 build\instalador.iss
;
; Normalmente no se llama a mano: lo hace build\build.ps1 despues de compilar.
;
; Que deja instalado
; ------------------
;   * La aplicacion en Archivos de programa.
;   * Acceso directo en el menu Inicio y, si se marca, en el escritorio.
;   * Una regla del firewall de Windows para que el celular pueda entrar.
;   * Un desinstalador en "Aplicaciones instaladas".
;
; Por que pide permiso de administrador
; -------------------------------------
; Por la regla del firewall. El celular se conecta *hacia* la PC, y Windows
; bloquea las conexiones entrantes de un programa desconocido. Sin la regla, el
; usuario ve el aviso del firewall al abrir la aplicacion por primera vez y, si
; le da a "Cancelar" (que es lo que hace casi todo el mundo), el telefono nunca
; conecta y no hay forma facil de darse cuenta del porque. Se prefiere una
; ventana de permisos al instalar, una sola vez, que ese callejon sin salida.
;
; El driver del mando virtual (ViGEmBus) NO se instala aqui: lo ofrece la propia
; aplicacion al arrancar, preguntando antes y enseniando de donde lo baja.

#ifndef Version
  #define Version "0.0.0"
#endif

#define Nombre     "AppGiroscopio"
#define Publicador "AppGiroscopio"
#define Web        "https://github.com/Oscar-X11/AppGiroscopio"
#define Ejecutable "AppGiroscopio.exe"
#define Raiz       AddBackslash(SourcePath) + "..\"

[Setup]
; Este identificador no se cambia nunca: es lo que hace que instalar la version
; nueva reemplace a la vieja en vez de dejar dos entradas en el panel de control.
AppId={{D2CC224E-BBAF-486A-8E69-11EBB11C860E}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
AppPublisher={#Publicador}
AppPublisherURL={#Web}
AppSupportURL={#Web}/issues
AppUpdatesURL={#Web}/releases
VersionInfoVersion={#Version}
VersionInfoDescription=Convierte tu celular en un mando para PC

DefaultDirName={autopf}\{#Nombre}
DefaultGroupName={#Nombre}
DisableProgramGroupPage=yes
LicenseFile={#Raiz}LICENSE
; Marca que deja el programa mientras corre (ver marcar_instancia en app.py).
; Sin esto, el instalador solo tiene el Administrador de reinicio de Windows,
; que cierra programas pidiendoselo a sus ventanas. AppGiroscopio no tiene
; ventana propia —la ventana es el navegador—, asi que ese mecanismo falla y el
; usuario acaba delante de "no pudo cerrar de forma automatica todas las
; aplicaciones", que no dice ni cual ni como. Con la marca, el instalador avisa
; antes y con un mensaje util.
AppMutex={#Nombre}Instancia,Global\{#Nombre}Instancia
UninstallDisplayIcon={app}\{#Ejecutable}
UninstallDisplayName={#Nombre}

OutputBaseFilename={#Nombre}-{#Version}-instalador
SetupIconFile={#Raiz}build\AppGiroscopio.ico
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

; El mando virtual (ViGEmBus) es de 64 bits y no existe version de 32.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
MinVersion=10.0

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
; El mensaje de fabrica dice "cierre todas las instancias", que no sirve de nada
; cuando el programa no tiene una ventana propia que cerrar.
es.SetupAppRunningError=AppGiroscopio esta abierto.%n%nCierra la ventana del panel y pulsa Aceptar para continuar.%n%nSi no ves ninguna ventana, abre el Administrador de tareas (Ctrl+Shift+Esc), busca AppGiroscopio en la lista y pulsa Finalizar tarea.
es.UninstallAppRunningError=AppGiroscopio esta abierto.%n%nCierra la ventana del panel y pulsa Aceptar para desinstalarlo.%n%nSi no ves ninguna ventana, abre el Administrador de tareas (Ctrl+Shift+Esc), busca AppGiroscopio en la lista y pulsa Finalizar tarea.

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "firewall"; Description: "Permitir que el celular se conecte (regla del firewall de Windows)"; GroupDescription: "Red:"

[Files]
; La carpeta entera que deja PyInstaller. El .exe va aparte y primero para que
; el instalador pueda comprobarlo y sacar de el la version.
Source: "{#Raiz}dist\{#Nombre}\{#Ejecutable}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Raiz}dist\{#Nombre}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Raiz}LICENSE"; DestDir: "{app}"; DestName: "LICENCIA.txt"; Flags: ignoreversion
Source: "{#Raiz}README.md"; DestDir: "{app}"; DestName: "LEEME.md"; Flags: ignoreversion

[Icons]
Name: "{group}\{#Nombre}"; Filename: "{app}\{#Ejecutable}"
Name: "{group}\Guia de uso"; Filename: "{app}\LEEME.md"
Name: "{group}\{cm:UninstallProgram,{#Nombre}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\{#Ejecutable}"; Tasks: escritorio

[Run]
; La regla vieja se borra antes de crear la nueva: si no, cada actualizacion
; dejaria una regla mas con el mismo nombre apuntando a rutas distintas.
Filename: "{sys}\netsh.exe"; \
  Parameters: "advfirewall firewall delete rule name=""{#Nombre}"""; \
  Flags: runhidden; Tasks: firewall
; Solo redes privadas y de dominio. En una red publica (un cafe, un aeropuerto)
; la PC no deberia aceptar nada, y para jugar siempre se esta en casa.
Filename: "{sys}\netsh.exe"; \
  Parameters: "advfirewall firewall add rule name=""{#Nombre}"" dir=in action=allow \
program=""{app}\{#Ejecutable}"" enable=yes profile=private,domain \
description=""Deja que el celular se conecte a AppGiroscopio por la red local."""; \
  StatusMsg: "Permitiendo la conexion del celular..."; Flags: runhidden; Tasks: firewall

Filename: "{app}\{#Ejecutable}"; Description: "{cm:LaunchProgram,{#Nombre}}"; \
  Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; \
  Parameters: "advfirewall firewall delete rule name=""{#Nombre}"""; \
  Flags: runhidden; RunOnceId: "QuitarReglaFirewall"

[UninstallDelete]
; PyInstaller descomprime aqui al arrancar; si quedo algo a medias, fuera.
Type: filesandordirs; Name: "{app}\_internal"

[Code]
// Los ajustes, el certificado y los perfiles del usuario viven fuera de {app},
// asi que una desinstalacion normal no los toca (y reinstalar los conserva).
// Se pregunta explicitamente porque el certificado autofirmado es lo unico que
// alguien podria querer borrar de verdad al irse.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Datos: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Datos := ExpandConstant('{%USERPROFILE}\.appgiroscopio');
    if DirExists(Datos) then
      if MsgBox('¿Borrar tambien tus ajustes, perfiles y el certificado?' + #13#10#13#10 +
                Datos + #13#10#13#10 +
                'Si piensas volver a instalar AppGiroscopio, responde No.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Datos, True, True, True);
  end;
end;
