"""Certificado TLS autofirmado para servir la app al celular.

Los navegadores solo dan acceso al giroscopio y al acelerometro en un "contexto
seguro". `http://192.168.x.x` no lo es, asi que el receptor tiene que hablar
HTTPS aunque sea en la red local. Como no hay una autoridad certificadora que
pueda firmar un certificado para una IP privada, generamos uno propio.

El certificado incluye todas las IPs locales de la PC en el campo SAN, de modo
que el navegador solo se queja una vez ("conexion no privada" -> Avanzado ->
Continuar) y despues recuerda la excepcion.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import logging
import shutil
import ssl
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

CERT_VALID_DAYS = 3650


def ensure_certificate(cert_path: Path, key_path: Path, hostnames: list[str]) -> None:
    """Genera el par certificado/llave si falta o si ya no cubre estas IPs.

    Se intenta primero con la libreria `cryptography` y, si no esta o esta mal
    instalada, con el `openssl` del sistema. Que falle la generacion del
    certificado deja al usuario sin sensores en el celular, asi que vale la
    pena tener dos caminos.
    """
    if cert_path.exists() and key_path.exists() and _covers(cert_path, hostnames):
        return

    errors: list[str] = []
    for generator in (_generate_with_cryptography, _generate_with_openssl):
        try:
            generator(cert_path, key_path, hostnames)
            return
        except BaseException as exc:  # noqa: BLE001
            # `cryptography` mal instalada puede lanzar un panic de Rust, que
            # hereda de BaseException y no de Exception. Se atrapa igual, pero
            # sin tragarse las senales de salida del usuario.
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            errors.append(f"{generator.__name__}: {exc}")
            log.debug("fallo %s: %s", generator.__name__, exc)

    raise RuntimeError(
        "no se pudo generar el certificado HTTPS.\n      " + "\n      ".join(errors)
    )


def build_ssl_context(cert_path: Path, key_path: Path) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return context


def _covers(cert_path: Path, hostnames: list[str]) -> bool:
    """¿El certificado que ya existe sigue siendo valido para estas IPs?

    Si la IP de la PC cambio (otra WiFi, DHCP), el certificado viejo ya no
    sirve y hay que regenerarlo.
    """
    covered = _covers_with_cryptography(cert_path, hostnames)
    if covered is None:
        covered = _covers_with_openssl(cert_path, hostnames)
    # Si no se pudo revisar con ninguno de los dos, se da por bueno: es mejor
    # arrancar con un certificado dudoso que no arrancar.
    return True if covered is None else covered


def _covers_with_cryptography(cert_path: Path, hostnames: list[str]) -> bool | None:
    try:
        from cryptography import x509
        from cryptography.x509.oid import ExtensionOID
    except BaseException:  # noqa: BLE001 - puede ser un panic, no solo ImportError
        return None

    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    except Exception:
        return False

    if cert.not_valid_after_utc < dt.datetime.now(dt.timezone.utc):
        return False

    try:
        san = cert.extensions.get_extension_for_oid(ExtensionOID.SUBJECT_ALTERNATIVE_NAME).value
    except x509.ExtensionNotFound:
        return False

    present = {str(v) for v in san.get_values_for_type(x509.DNSName)}
    present |= {str(v) for v in san.get_values_for_type(x509.IPAddress)}
    return all(host in present for host in hostnames)


def _covers_with_openssl(cert_path: Path, hostnames: list[str]) -> bool | None:
    openssl = shutil.which("openssl")
    if openssl is None:
        return None
    try:
        result = subprocess.run(
            [openssl, "x509", "-in", str(cert_path), "-noout", "-text", "-checkend", "0"],
            capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return False  # vencido o ilegible

    text = result.stdout
    marker = "X509v3 Subject Alternative Name:"
    if marker not in text:
        return False
    san_line = text.split(marker, 1)[1].split("\n")[1]
    entries = {part.strip().split(":", 1)[-1] for part in san_line.split(",")}
    return all(host in entries for host in hostnames)


def _generate_with_cryptography(cert_path: Path, key_path: Path, hostnames: list[str]) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    log.info("generando certificado autofirmado para %s", ", ".join(hostnames))

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "AppGiroscopio"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "AppGiroscopio Receiver"),
    ])

    alt_names: list[x509.GeneralName] = []
    for host in hostnames:
        try:
            alt_names.append(x509.IPAddress(ipaddress.ip_address(host)))
        except ValueError:
            alt_names.append(x509.DNSName(host))

    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=CERT_VALID_DAYS))
        .add_extension(x509.SubjectAlternativeName(alt_names), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )

    cert_path.parent.mkdir(parents=True, exist_ok=True)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    _protect(key_path)


def _generate_with_openssl(cert_path: Path, key_path: Path, hostnames: list[str]) -> None:
    """Plan B: el `openssl` del sistema.

    Se usa cuando `cryptography` no esta instalada o quedo mal enlazada (pasa
    seguido en Linux cuando faltan los binarios de cffi).
    """
    openssl = shutil.which("openssl")
    if openssl is None:
        raise RuntimeError("no hay 'openssl' en el PATH")

    log.info("generando certificado autofirmado con openssl para %s", ", ".join(hostnames))

    san_entries = []
    for host in hostnames:
        try:
            ipaddress.ip_address(host)
            san_entries.append(f"IP:{host}")
        except ValueError:
            san_entries.append(f"DNS:{host}")

    config = (
        "[req]\n"
        "distinguished_name = dn\n"
        "x509_extensions = ext\n"
        "prompt = no\n"
        "[dn]\n"
        "CN = AppGiroscopio\n"
        "O = AppGiroscopio Receiver\n"
        "[ext]\n"
        "basicConstraints = critical,CA:TRUE\n"
        f"subjectAltName = {','.join(san_entries)}\n"
    )

    cert_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".cnf", delete=False) as handle:
        handle.write(config)
        config_path = handle.name

    try:
        result = subprocess.run(
            [
                openssl, "req", "-x509", "-nodes",
                "-newkey", "rsa:2048",
                "-days", str(CERT_VALID_DAYS),
                "-keyout", str(key_path),
                "-out", str(cert_path),
                "-config", config_path,
            ],
            capture_output=True, text=True, timeout=120,
        )
    finally:
        Path(config_path).unlink(missing_ok=True)

    if result.returncode != 0:
        raise RuntimeError(f"openssl fallo: {result.stderr.strip().splitlines()[-1:] or result.stderr}")

    _protect(key_path)


def _protect(key_path: Path) -> None:
    """La llave privada no tiene por que ser legible para todo el sistema."""
    try:
        key_path.chmod(0o600)
    except OSError:
        pass  # en Windows los permisos POSIX no aplican
