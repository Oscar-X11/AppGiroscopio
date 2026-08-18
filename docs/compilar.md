# Compilar la aplicacion de Windows

Esto es para quien quiera armar el `.exe` y el instalador desde el codigo.
Para **usar** AppGiroscopio no hace falta nada de esto: baja el instalador ya
hecho de [Releases](https://github.com/Oscar-X11/AppGiroscopio/releases).

## Lo que sale

| Archivo | Que es |
|---------|--------|
| `dist\AppGiroscopio\` | La aplicacion compilada, lista para ejecutar |
| `dist\AppGiroscopio-1.0.0-portable.zip` | Lo mismo comprimido: se descomprime y se abre, sin instalar |
| `dist\AppGiroscopio-1.0.0-instalador.exe` | Instalador con accesos directos, regla de firewall y desinstalador |

## La forma corta: dejar que lo compile GitHub

No hace falta Windows ni instalar nada. En la pestania **Actions** del
repositorio, entra en *Compilar para Windows* y toca **Run workflow**. Cuando
termine, el instalador y el ZIP quedan colgados de esa ejecucion.

Al publicar una etiqueta se crea ademas una Release con los dos archivos:

```bash
git tag v1.0.0
git push origin v1.0.0
```

## La forma larga: compilar en tu PC

Necesitas:

* **Windows de 64 bits** — un `.exe` de Windows solo se puede armar en Windows.
* **[Python 3.10+](https://www.python.org/downloads/)**, marcando *Add Python to PATH*.
* **[Inno Setup 6](https://jrsoftware.org/isdl.php)** — solo para el instalador.
  Sin el salen igual el programa y el ZIP.

Despues, desde la carpeta del proyecto:

```powershell
powershell -ExecutionPolicy Bypass -File build\build.ps1
```

El script se encarga de todo: crea un entorno virtual aparte (`.venv-build`),
instala las dependencias, compila, arma el ZIP y llama a Inno Setup.

```powershell
build\build.ps1 -Limpiar          # borrar lo anterior y empezar de cero
build\build.ps1 -SinInstalador    # solo el programa y el ZIP
```

## Que hay dentro de `build\`

| Archivo | Para que |
|---------|----------|
| `AppGiroscopio.spec` | Receta de PyInstaller: que se mete en el `.exe` y que no |
| `instalador.iss` | Receta de Inno Setup: accesos directos, firewall, desinstalador |
| `build.ps1` | El script que llama a los dos anteriores en orden |
| `AppGiroscopio.ico` | El icono, con siete tamanios dentro |

El icono se genera desde el mismo dibujo que usa la app web, y va versionado
para que compilar no dependa de tener un navegador a mano. Si cambias
`web/icons/icon.svg`, regeneralo:

```bash
python tools/hacer_icono.py
```

## Decisiones que igual te preguntas

**Por que una carpeta y no un `.exe` suelto.** PyInstaller puede meter todo en
un unico archivo, pero entonces se descomprime entero en `%TEMP%` cada vez que
se abre: un par de segundos de espera en cada arranque y, peor, un patron que
muchos antivirus marcan como sospechoso. El instalador esconde la carpeta de
todas formas, y para repartir a mano esta el ZIP.

**Por que el instalador pide permiso de administrador.** Por la regla del
firewall de Windows. El celular se conecta *hacia* la PC, y Windows bloquea las
conexiones entrantes de un programa que no conoce. Sin la regla, la primera vez
que abres la aplicacion salta el aviso del firewall; si le das a *Cancelar* —que
es lo que hace casi todo el mundo— el celular no conecta nunca y no hay ninguna
pista de por que. Se prefiere una ventana de permisos al instalar, una sola vez.

La regla se pone solo para redes **privadas y de dominio**. En una red publica
la PC no acepta nada.

**Por que el driver no se instala aqui.** ViGEmBus lo ofrece la propia
aplicacion al arrancar, mostrando la version y la direccion exacta de donde lo
baja, y sin hacer nada si dices que no. Meterlo en el instalador significaria
instalar un driver de kernel a alguien que solo queria probar la aplicacion.

**Por que la ventana es un navegador.** El panel de la PC se abre con
`chrome --app=`, que da una ventana sin pestanias ni barra de direcciones. Se
descarto una interfaz nativa (Tkinter): el panel comparte estilo y codigo con
las paginas que la aplicacion ya sirve, y asi no hay dos interfaces que
mantener. Si no hay Chrome ni Edge, se abre en el navegador por defecto.

## Si algo falla

**`No encontre Python`** — instalalo marcando *Add Python to PATH*, y abre una
consola nueva (la vieja conserva el PATH viejo).

**`Inno Setup no esta instalado`** — no es un error: el programa y el ZIP ya
estan en `dist\`. Instala Inno Setup solo si quieres el instalador.

**El antivirus borra el `.exe` recien compilado** — pasa con ejecutables de
PyInstaller sin firmar. Es un falso positivo por como esta armado el archivo, no
por lo que hace. Agrega una excepcion para la carpeta `dist\`, o usa el
instalador que compila GitHub.

**Se queda parado en "dependencias"** — es vgamepad. No publica un paquete ya
compilado, asi que pip ejecuta su instalador, y ese abre el asistente de
ViGEmBus en una ventana que puede quedar detras de la consola. Buscala en la
barra de tareas y acepta. Si ya tenias ViGEmBus instalado esto no pasa.

(En GitHub Actions no hay nadie para aceptar el asistente, por eso el flujo
instala el driver en silencio antes de llamar a pip.)

**`PyInstaller fallo`** con algo sobre `cryptography` — borra `.venv-build` y
vuelve a ejecutar `build.ps1`; casi siempre es una instalacion a medias.
