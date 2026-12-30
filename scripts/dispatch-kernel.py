#!/usr/bin/env python3
"""Dispatch the pinned FPK kernel workflow and retrieve its verified artifact."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config/rom-builder.defaults.json"
API = "https://api.github.com"
TOKEN = os.environ.get("KERNEL_REPO_TOKEN", "").strip()


def fail(message: str) -> None:
    print(f"::error::{message}", file=sys.stderr)
    raise SystemExit(2)


def api_request(method: str, path: str, payload: dict | None = None) -> bytes:
    if not TOKEN:
        fail("Falta el secreto KERNEL_REPO_TOKEN en el repositorio ROM Builder.")
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "A35X-ROM-Builder",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", "replace")
        fail(f"GitHub API {method} {path} respondió HTTP {exc.code}: {detail}")
    except urllib.error.URLError as exc:
        fail(f"No se pudo contactar GitHub API: {exc}")


def api_json(path: str) -> dict:
    raw = api_request("GET", path)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        fail(f"GitHub API devolvió una respuesta JSON inválida para {path}")


def parse_kv(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result


def verify_payload(directory: Path, android_version: str) -> None:
    required = [
        "Image",
        "s5e8835.dtb",
        "kernel.release",
        "source.txt",
        "modules.order",
        "modules.load",
        "modules.load.paths",
        "SHA256SUMS",
    ]
    missing = [name for name in required if not (directory / name).is_file()]
    if missing:
        fail("El artefacto del kernel está incompleto; faltan: " + ", ".join(missing))

    sums = directory / "SHA256SUMS"
    checked = 0
    for line in sums.read_text(encoding="utf-8").splitlines():
        if len(line) < 66:
            fail("SHA256SUMS contiene una línea mal formada.")
        expected, filename = line[:64], line[66:].strip()
        if filename.startswith("*"):
            filename = filename[1:]
        while filename.startswith("./"):
            filename = filename[2:]
        rel = PurePosixPath(filename)
        if rel.is_absolute() or ".." in rel.parts:
            fail(f"Ruta insegura dentro de SHA256SUMS: {filename}")
        file_path = directory.joinpath(*rel.parts)
        if not file_path.is_file():
            fail(f"SHA256SUMS referencia un archivo ausente: {filename}")
        actual = hashlib.sha256(file_path.read_bytes()).hexdigest()
        if actual != expected:
            fail(f"SHA-256 incorrecto para {filename}")
        checked += 1
    if checked == 0:
        fail("SHA256SUMS está vacío.")

    source = parse_kv(directory / "source.txt")
    if source.get("android") != android_version:
        fail("El kernel descargado no corresponde a la versión Android solicitada.")
    if source.get("fpk") != "1" or source.get("ksu") != "0":
        fail("El artefacto no es FPK v1 Stock sin KernelSU.")
    release = (directory / "kernel.release").read_text(encoding="utf-8").strip()
    if not release or source.get("kernel_release") != release:
        fail("kernel.release no coincide con la identidad declarada en source.txt.")
    image = (directory / "Image").read_bytes()
    if len(image) < 60 or image[56:60] != b"ARMd":
        fail("Image no contiene la firma ARM64 esperada.")
    dtb = (directory / "s5e8835.dtb").read_bytes()
    if not dtb.startswith(bytes.fromhex("d00dfeed")):
        fail("El DTB no contiene la cabecera FDT esperada.")

    order = [line.strip() for line in (directory / "modules.order").read_text().splitlines() if line.strip()]
    load = [line.strip() for line in (directory / "modules.load").read_text().splitlines() if line.strip()]
    paths = [line.strip() for line in (directory / "modules.load.paths").read_text().splitlines() if line.strip()]
    modules_root = directory / "modules"
    actual_modules = {
        p.relative_to(modules_root).as_posix()
        for p in modules_root.rglob("*.ko")
        if p.is_file()
    }
    if not order or set(order) != actual_modules:
        fail("modules.order no coincide con los módulos .ko exportados.")
    if len(load) != len(order) or len(set(load)) != len(load):
        fail("modules.load tiene entradas ausentes o nombres duplicados.")
    if paths != order:
        fail("modules.load.paths no coincide con modules.order.")
    expected_names = [PurePosixPath(item).name for item in order]
    if load != expected_names:
        fail("modules.load no conserva el orden/nombre de modules.order.")
    if not any((directory / "dtbo").glob("*.dtbo")):
        fail("El artefacto no contiene los DTBO individuales compilados.")

    print(f"Kernel artifact validado: {checked} checksums, {len(order)} módulos, release {release}.")


def main() -> None:
    if not CONFIG_PATH.is_file():
        fail("No existe config/rom-builder.defaults.json.")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    source_cfg = config.get("kernel", {}).get("source", {})
    if not source_cfg.get("enabled"):
        fail("El perfil no tiene habilitado el kernel source.")
    repository_url = source_cfg.get("repository", "").rstrip("/")
    parsed = urllib.parse.urlparse(repository_url)
    if parsed.netloc != "github.com":
        fail("El repositorio de kernel configurado no es un repositorio GitHub válido.")
    repo = parsed.path.strip("/")
    if repo.count("/") != 1:
        fail("El repositorio de kernel debe tener formato owner/repository.")
    ref = source_cfg.get("workflow_ref", "")
    expected_sha = source_cfg.get("revision", "")
    workflow_file = source_cfg.get("workflow_file", ".github/workflows/kernel-build.yml")
    workflow_name = Path(workflow_file).name
    variant = source_cfg.get("variant", "")
    android_version = os.environ.get("ANDROID_VERSION", str(config.get("android", {}).get("version", "15")))

    if android_version != "15" or variant != "fpk":
        fail("El perfil actualmente validado admite únicamente Android 15 + FPK v1 Stock.")
    if len(expected_sha) != 40 or any(c not in "0123456789abcdef" for c in expected_sha.lower()):
        fail("La revisión del kernel debe ser un SHA-1 de commit de 40 caracteres.")
    if not ref:
        fail("Falta kernel.source.workflow_ref en la configuración.")

    ref_path = urllib.parse.quote(ref, safe="/")
    branch_info = api_json(f"/repos/{repo}/git/ref/heads/{ref_path}")
    actual_sha = branch_info.get("object", {}).get("sha", "")
    if actual_sha.lower() != expected_sha.lower():
        fail(
            f"El kernel workflow_ref apunta a {actual_sha}, pero el perfil está fijado a "
            f"{expected_sha}. Actualiza el pin tras revisar el cambio."
        )

    started = datetime.now(timezone.utc)
    dispatch_path = f"/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow_name)}/dispatches"
    api_request("POST", dispatch_path, {
        "ref": ref,
        "inputs": {"android_version": android_version, "variant": variant},
    })
    print(f"Kernel workflow solicitado: {repo}@{ref} ({variant}, Android {android_version}).")

    query = urllib.parse.urlencode({
        "branch": ref,
        "event": "workflow_dispatch",
        "per_page": "20",
    })
    deadline = time.monotonic() + 6 * 60 * 60
    run = None
    while time.monotonic() < deadline:
        response = api_json(f"/repos/{repo}/actions/runs?{query}")
        candidates = []
        for item in response.get("workflow_runs", []):
            if item.get("path") != workflow_file:
                continue
            if item.get("head_branch") != ref or item.get("head_sha") != expected_sha:
                continue
            created = datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
            if created >= started - timedelta(minutes=2):
                candidates.append(item)
        if candidates:
            run = sorted(candidates, key=lambda item: item["created_at"], reverse=True)[0]
            if run.get("status") == "completed":
                if run.get("conclusion") != "success":
                    fail(f"Falló la compilación del kernel. Run: {run.get('html_url')}")
                break
        time.sleep(30)
    else:
        fail("Tiempo agotado esperando la compilación remota del kernel (6 horas).")

    artifacts_path = f"/repos/{repo}/actions/runs/{run['id']}/artifacts?per_page=100"
    artifacts = api_json(artifacts_path).get("artifacts", [])
    expected_name = f"fpk-a35-android-{android_version}-{variant}-{run['run_number']}"
    artifact = next((item for item in artifacts if item.get("name") == expected_name), None)
    if not artifact:
        fail(f"El run terminó, pero no publicó el artefacto esperado: {expected_name}")
    if artifact.get("expired"):
        fail("El artefacto del kernel ya expiró.")

    temp = Path(os.environ.get("RUNNER_TEMP", "/tmp"))
    destination = temp / "fpk-kernel"
    archive = temp / "fpk-kernel-artifact.zip"
    shutil.rmtree(destination, ignore_errors=True)
    destination.mkdir(parents=True, exist_ok=True)

    download_path = f"/repos/{repo}/actions/artifacts/{artifact['id']}/zip"
    archive.write_bytes(api_request("GET", download_path))
    try:
        with zipfile.ZipFile(archive) as zf:
            for item in zf.infolist():
                rel = PurePosixPath(item.filename)
                if rel.is_absolute() or ".." in rel.parts:
                    fail(f"Ruta insegura en el ZIP del artefacto: {item.filename}")
            zf.extractall(destination)
    except zipfile.BadZipFile:
        fail("GitHub no entregó un ZIP válido para el artefacto del kernel.")
    finally:
        archive.unlink(missing_ok=True)

    verify_payload(destination, android_version)
    run_info = {
        "repository": repo,
        "workflow_ref": ref,
        "head_sha": run["head_sha"],
        "run_id": run["id"],
        "run_number": run["run_number"],
        "run_url": run.get("html_url", ""),
        "artifact_id": artifact["id"],
        "artifact_name": artifact["name"],
        "android_version": android_version,
        "variant": variant,
    }
    (destination / "kernel-build-run.json").write_text(
        json.dumps(run_info, indent=2) + "\n", encoding="utf-8"
    )
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write(f"run_id={run['id']}\n")
            stream.write(f"artifact_name={artifact['name']}\n")
    print(f"Kernel listo. Run remoto: {run.get('html_url')}")


if __name__ == "__main__":
    main()
