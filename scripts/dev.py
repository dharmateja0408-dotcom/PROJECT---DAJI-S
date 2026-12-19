
#!/usr/bin/env python3
"""Start DAJIS locally with PostgreSQL, FastAPI and Vite."""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = ROOT / ".env.example"
NPM = "npm.cmd" if os.name == "nt" else "npm"


def fail(message: str) -> None:
    raise RuntimeError(message)


def run(command: list[str], cwd: Path = ROOT) -> None:
    print("\n+", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_env(lines: list[str]) -> dict[str, str]:
    values = {}
    for line in lines:
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
        if match:
            values[match.group(1)] = (
                match.group(2).strip().strip('"').strip("'")
            )
    return values


def set_env(lines: list[str], key: str, value: str) -> None:
    for index, line in enumerate(lines):
        if line.startswith(f"{key}="):
            lines[index] = f"{key}={value}"
            return
    lines.append(f"{key}={value}")


def existing_compose_database_port() -> int | None:
    """Find this Compose project's currently published database port."""
    result = subprocess.run(
        ["docker", "compose", "ps", "-q", "postgres"],
        capture_output=True,
        text=True,
        check=True,
    )
    if not result.stdout.strip():
        return None

    result = subprocess.run(
        ["docker", "compose", "port", "postgres", "5432"],
        capture_output=True,
        text=True,
        check=True,
    )

    address = result.stdout.strip().splitlines()[0]
    host, port_text = address.rsplit(":", 1)

    if host.strip("[]") not in ("127.0.0.1", "localhost"):
        fail("PostgreSQL must be bound to the local loopback interface.")

    return int(port_text)


def choose_postgres_port(preferred_port: int) -> int:
    existing_port = existing_compose_database_port()

    if existing_port is not None:
        print(f"Reusing Compose PostgreSQL on port {existing_port}.")
        return existing_port

    for port in range(preferred_port, preferred_port + 100):
        if port_is_available(port):
            print(f"Selected PostgreSQL host port: {port}")
            return port

    fail("No available PostgreSQL port found.")


def prepare_environment() -> dict[str, str]:
    if not ENV_FILE.exists():
        if not ENV_EXAMPLE.exists():
            fail("Missing root .env.example file.")
        shutil.copyfile(ENV_EXAMPLE, ENV_FILE)
        print("Created local .env file.")

    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    values = read_env(lines)

    db_name = values.get("POSTGRES_DB") or "dajis"
    db_user = values.get("POSTGRES_USER") or "dajis_user"
    password = values.get("POSTGRES_PASSWORD", "")

    if not password or "replace-with" in password.lower():
        password = secrets.token_urlsafe(32)
        set_env(lines, "POSTGRES_PASSWORD", password)

    jwt_secret = values.get("JWT_SECRET_KEY", "")
    if not jwt_secret or "replace-with" in jwt_secret.lower():
        jwt_secret = secrets.token_hex(32)
        set_env(lines, "JWT_SECRET_KEY", jwt_secret)
    elif len(jwt_secret) < 64:
        fail("JWT_SECRET_KEY must contain at least 64 characters.")

    try:
        preferred_port = int(values.get("POSTGRES_PORT", "5433"))
    except ValueError:
        fail("POSTGRES_PORT must be a valid integer.")

    if not 1024 <= preferred_port <= 65535:
        fail("POSTGRES_PORT must be between 1024 and 65535.")

    postgres_port = choose_postgres_port(preferred_port)
    set_env(lines, "POSTGRES_PORT", str(postgres_port))

    database_url = (
        "postgresql+psycopg://"
        f"{quote(db_user, safe='')}:{quote(password, safe='')}"
        f"@127.0.0.1:{postgres_port}/{quote(db_name, safe='')}"
    )
    set_env(lines, "DATABASE_URL", database_url)

    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if os.name != "nt":
        ENV_FILE.chmod(0o600)

    print("Local environment configured. Secrets were not displayed.")

    return {
        "POSTGRES_DB": db_name,
        "POSTGRES_USER": db_user,
        "POSTGRES_PORT": str(postgres_port),
    }


def check_prerequisites() -> None:
    if sys.version_info[:2] != (3, 12):
        fail("Python 3.12 is required. Use python3.12 to run this script.")

    for tool in ("docker", "node", NPM):
        if shutil.which(tool) is None:
            fail(f"{tool} is required but was not found.")

    node_version = subprocess.check_output(
        ["node", "--version"], text=True
    ).strip()

    try:
        node_major = int(node_version.lstrip("v").split(".")[0])
    except ValueError:
        fail(f"Could not identify Node.js version: {node_version}")

    if node_major < 24:
        fail(f"Node.js 24 or newer is required. Found {node_version}.")

    subprocess.run(["docker", "compose", "version"], check=True)
    subprocess.run(
        ["docker", "info"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def start_database(db: dict[str, str]) -> None:
    check_command = [
        "docker", "compose", "exec", "-T", "postgres",
        "pg_isready",
        "-U", db["POSTGRES_USER"],
        "-d", db["POSTGRES_DB"],
    ]

    existing = subprocess.run(
        check_command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    if existing.returncode == 0:
        print(
            f"PostgreSQL is already healthy on "
            f"127.0.0.1:{db['POSTGRES_PORT']}."
        )
        return

    run(["docker", "compose", "up", "-d", "postgres"])

    print("\nWaiting for PostgreSQL...", flush=True)

    for _ in range(45):
        result = subprocess.run(
            check_command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if result.returncode == 0:
            print("PostgreSQL is ready.")
            return
        time.sleep(2)

    fail("PostgreSQL did not start. Check: docker compose logs postgres")



def prepare_backend() -> Path:
    python = (
        BACKEND / ".venv" /
        ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )

    if not python.exists():
        run([sys.executable, "-m", "venv", ".venv"], cwd=BACKEND)

    marker = BACKEND / ".venv" / ".dajis-requirements.sha256"
    requirements = BACKEND / "requirements.txt"
    current_hash = sha256(requirements)

    if not marker.exists() or marker.read_text().strip() != current_hash:
        run([str(python), "-m", "pip", "install", "--upgrade", "pip"])
        run(
            [str(python), "-m", "pip", "install", "-r", "requirements.txt"],
            cwd=BACKEND,
        )
        marker.write_text(current_hash, encoding="utf-8")
    else:
        print("Backend dependencies are already installed.")

    run([str(python), "-m", "alembic", "upgrade", "head"], cwd=BACKEND)
    return python


def prepare_frontend() -> None:
    lockfile = FRONTEND / "package-lock.json"
    marker = FRONTEND / "node_modules" / ".dajis-package-lock.sha256"
    current_hash = sha256(lockfile)

    if (
        not (FRONTEND / "node_modules").exists()
        or not marker.exists()
        or marker.read_text().strip() != current_hash
    ):
        run(["npm", "ci"], cwd=FRONTEND)
        marker.write_text(current_hash, encoding="utf-8")
    else:
        print("Frontend dependencies are already installed.")


def port_is_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def choose_frontend_port() -> int:
    for port in range(5173, 5191):
        if port_is_available(port):
            return port
    fail("No available frontend port found between 5173 and 5190.")


def wait_for_backend(process: subprocess.Popen, port: int) -> None:
    for _ in range(30):
        if process.poll() is not None:
            fail("Backend stopped during startup.")

        try:
            with urlopen(
                f"http://127.0.0.1:{port}/api/v1/health", timeout=2
            ) as response:
                if response.status == 200:
                    print("Backend health check passed.")
                    return
        except (URLError, TimeoutError, OSError):
            time.sleep(1)

    fail(f"Backend did not become healthy on port {port}.")


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return

    process.terminate()
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def start_application(python: Path, frontend_port: int) -> None:
    backend = None
    frontend = None

    try:
        if not port_is_available(8000):
            fail("Backend port 8000 became occupied before startup.")

        print("\nStarting DAJIS backend...", flush=True)
        backend = subprocess.Popen(
            [
                str(python), "-m", "uvicorn",
                "app.main:app",
                "--host", "127.0.0.1",
                "--port", "8000",
            ],
            cwd=BACKEND,
        )

        wait_for_backend(backend, 8000)

        if not port_is_available(frontend_port):
            fail(f"Frontend port {frontend_port} became occupied.")

        print("\nStarting DAJIS frontend...", flush=True)
        frontend = subprocess.Popen(
            [
                NPM, "run", "dev", "--",
                "--host", "127.0.0.1",
                "--port", str(frontend_port),
                "--strictPort",
            ],
            cwd=FRONTEND,
        )

        for _ in range(20):
            if frontend.poll() is not None:
                fail("Frontend stopped during startup.")

            try:
                with urlopen(
                    f"http://127.0.0.1:{frontend_port}", timeout=2
                ) as response:
                    if response.status == 200:
                        break
            except (URLError, TimeoutError, OSError):
                time.sleep(1)
        else:
            fail(f"Frontend did not become healthy on port {frontend_port}.")

        print("\nDAJIS is running!")
        print(f"Frontend: http://127.0.0.1:{frontend_port}")
        print("Backend:  http://127.0.0.1:8000")
        print("API docs: http://127.0.0.1:8000/docs")
        print("\nPress Ctrl+C to stop the application.")
        print("PostgreSQL will remain running.")

        while True:
            if backend.poll() is not None:
                fail("Backend stopped unexpectedly.")
            if frontend.poll() is not None:
                fail("Frontend stopped unexpectedly.")
            time.sleep(1)

    except KeyboardInterrupt:
        print("\nStopping DAJIS...")

    finally:
        stop_process(frontend)
        stop_process(backend)



def check_ollama() -> None:
    if shutil.which("ollama") is None:
        print("\nOllama is optional. Install it for local AI features.")
        return

    result = subprocess.run(
        ["ollama", "list"], capture_output=True, text=True
    )

    if result.returncode != 0 or "qwen3.5:4b" not in result.stdout:
        print("\nOptional AI model not detected.")
        print("Install it with: ollama pull qwen3.5:4b")


def main() -> None:
    print("DAJIS Local Development Launcher")

    check_prerequisites()

    if not port_is_available(8000):
        fail("Port 8000 is already in use. Stop the existing backend first.")

    frontend_port = choose_frontend_port()
    print(f"Selected frontend port: {frontend_port}")

    db = prepare_environment()
    check_ollama()
    start_database(db)

    python = prepare_backend()
    prepare_frontend()
    start_application(python, frontend_port)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError) as error:
        print(f"\nDAJIS startup failed: {error}", file=sys.stderr)
        sys.exit(1)
