<#
.SYNOPSIS
    Compila AppGiroscopio: el programa, el ZIP portable y el instalador.

.DESCRIPTION
    Un solo comando desde la carpeta del proyecto:

        powershell -ExecutionPolicy Bypass -File build\build.ps1

    Deja en dist\ :
        AppGiroscopio\                          la aplicacion ya compilada
        AppGiroscopio-1.0.0-portable.zip        para repartir sin instalar
        AppGiroscopio-1.0.0-instalador.exe      con accesos directos y desinstalador

    El instalador solo se arma si esta Inno Setup; sin el, los otros dos salen
    igual y el script lo dice al final.

.PARAMETER SinInstalador
    No intentar armar el instalador aunque Inno Setup este.

.PARAMETER Limpiar
    Borrar dist\ y el trabajo intermedio antes de empezar.
#>
[CmdletBinding()]
param(
    [switch]$SinInstalador,
    [switch]$Limpiar
)

$ErrorActionPreference = 'Stop'
$Raiz    = Split-Path -Parent $PSScriptRoot
$Dist    = Join-Path $Raiz 'dist'
$Trabajo = Join-Path $Raiz 'build\obj'
$Venv    = Join-Path $Raiz '.venv-build'

function Paso($texto)  { Write-Host "`n== $texto" -ForegroundColor Cyan }
function Bien($texto)  { Write-Host "   $texto" -ForegroundColor Green }
function Ojo($texto)   { Write-Host "   $texto" -ForegroundColor Yellow }

# -- Version, de un solo sitio -------------------------------------------
$init = Get-Content (Join-Path $Raiz 'receiver\__init__.py') -Raw
if ($init -notmatch '__version__\s*=\s*"([^"]+)"') {
    throw "No encontre __version__ en receiver\__init__.py"
}
$Version = $Matches[1]
Write-Host "AppGiroscopio $Version" -ForegroundColor White

if ($Limpiar) {
    Paso 'Limpiando'
    foreach ($ruta in @($Dist, $Trabajo)) {
        if (Test-Path $ruta) { Remove-Item $ruta -Recurse -Force }
    }
    Bien 'dist\ y build\obj\ borrados'
}

# -- Python --------------------------------------------------------------
Paso 'Preparando el entorno de compilacion'
# 'py' es el lanzador que instala Python en Windows y sabe elegir version;
# si no esta, se prueba con los nombres sueltos.
$python = $null; $argsPython = @()
foreach ($opcion in @(@('py', '-3'), @('python'), @('python3'))) {
    if (Get-Command $opcion[0] -ErrorAction SilentlyContinue) {
        $python = $opcion[0]
        # Select-Object -Skip y no un rango: en PowerShell `1..0` cuenta hacia
        # atras, asi que con un solo elemento devolvia el propio ejecutable
        # como argumento y `python python -m venv` no existe.
        $argsPython = @($opcion | Select-Object -Skip 1)
        break
    }
}
if (-not $python) {
    throw "No encontre Python. Instalalo desde https://www.python.org/downloads/ (3.10 o mas)."
}

# Entorno propio para compilar: asi PyInstaller mete en el .exe exactamente
# estas dependencias y no lo que hubiera suelto en el Python del sistema.
if (-not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) {
    Write-Host "   creando $Venv"
    & $python @argsPython -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "No se pudo crear el entorno virtual en $Venv" }
}
$py = Join-Path $Venv 'Scripts\python.exe'

# --no-cache-dir porque la cache de pip da errores de permisos en algunas
# instalaciones de Windows, y aqui no aporta nada.
# Aviso antes de que aparezca solo: vgamepad no publica wheel, asi que pip
# ejecuta su setup.py, y ese setup.py abre el instalador de ViGEmBus si no lo
# encuentra ya puesto. Sin este mensaje parece que la compilacion se colgo.
if (-not (Test-Path "$env:SystemRoot\System32\drivers\ViGEmBus.sys")) {
    Ojo 'Puede aparecer un asistente de instalacion de ViGEmBus: acepta.'
    Ojo 'Lo abre vgamepad, y es justo el driver que necesita la aplicacion.'
}

function Instalar($que, $comoSeLlama) {
    & $py -m pip install --quiet --no-cache-dir @que
    if ($LASTEXITCODE -ne 0) { throw "No se pudo instalar $comoSeLlama." }
}
Instalar @('--upgrade', 'pip') 'pip'
Instalar @('-r', (Join-Path $Raiz 'requirements.txt')) 'las dependencias del receptor'
Instalar @('pyinstaller') 'PyInstaller'
Bien 'dependencias listas'

# -- Icono ---------------------------------------------------------------
$icono = Join-Path $Raiz 'build\AppGiroscopio.ico'
if (-not (Test-Path $icono)) {
    Ojo 'falta build\AppGiroscopio.ico; se compila sin icono'
    Ojo 'para generarlo:  python tools\hacer_icono.py   (necesita Chrome)'
}

# -- Compilacion ---------------------------------------------------------
Paso 'Compilando con PyInstaller'
& $py -m PyInstaller (Join-Path $Raiz 'build\AppGiroscopio.spec') `
    --noconfirm --distpath $Dist --workpath $Trabajo
if ($LASTEXITCODE -ne 0) { throw "PyInstaller fallo." }

$exe = Join-Path $Dist 'AppGiroscopio\AppGiroscopio.exe'
if (-not (Test-Path $exe)) { throw "No se genero $exe" }
$megas = [math]::Round((Get-ChildItem (Join-Path $Dist 'AppGiroscopio') -Recurse |
                        Measure-Object Length -Sum).Sum / 1MB, 1)
Bien "dist\AppGiroscopio\  ($megas MB)"

# -- ZIP portable --------------------------------------------------------
Paso 'Armando el ZIP portable'
$zip = Join-Path $Dist "AppGiroscopio-$Version-portable.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $Dist 'AppGiroscopio') -DestinationPath $zip
Bien (Split-Path $zip -Leaf)

# -- Instalador ----------------------------------------------------------
if ($SinInstalador) {
    Ojo 'instalador omitido (-SinInstalador)'
} else {
    Paso 'Armando el instalador'
    $iscc = $null
    $donde = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    )
    foreach ($ruta in $donde) { if (Test-Path $ruta) { $iscc = $ruta; break } }
    if (-not $iscc) {
        $suelto = Get-Command 'iscc' -ErrorAction SilentlyContinue
        if ($suelto) { $iscc = $suelto.Source }
    }

    if (-not $iscc) {
        Ojo 'Inno Setup no esta instalado: no hay instalador.'
        Ojo 'Bajalo de https://jrsoftware.org/isdl.php y vuelve a ejecutar esto.'
    } else {
        & $iscc "/DVersion=$Version" "/O$Dist" (Join-Path $Raiz 'build\instalador.iss')
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup fallo." }
        Bien "AppGiroscopio-$Version-instalador.exe"
    }
}

# -- Resumen -------------------------------------------------------------
Paso 'Listo'
Get-ChildItem $Dist | ForEach-Object {
    if ($_.PSIsContainer) {
        Write-Host ("   {0,-46} carpeta" -f $_.Name)
    } else {
        Write-Host ("   {0,-46} {1,8:N1} MB" -f $_.Name, ($_.Length / 1MB))
    }
}
Write-Host ''
