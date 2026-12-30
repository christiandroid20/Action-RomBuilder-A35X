#!/usr/bin/env python3
"""Inject a verified FPK v1 Stock kernel artifact into an A35X build workspace."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(2)


def parse_kv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def verify_checksums(artifact: Path) -> None:
    sums = artifact / "SHA256SUMS"
    if not sums.is_file():
        fail("El artefacto no contiene SHA256SUMS.")
    count = 0
    for line in sums.read_text(encoding="utf-8").splitlines():
        if len(line) < 66:
            fail("SHA256SUMS contiene una línea inválida.")
        expected, filename = line[:64], line[66:].strip()
        if filename.startswith("*"):
            filename = filename[1:]
        while filename.startswith("./"):
            filename = filename[2:]
        rel = PurePosixPath(filename)
        if rel.is_absolute() or ".." in rel.parts:
            fail(f"Ruta insegura en SHA256SUMS: {filename}")
        file_path = artifact.joinpath(*rel.parts)
        if not file_path.is_file():
            fail(f"Falta el archivo declarado en SHA256SUMS: {filename}")
        actual = hashlib.sha256(file_path.read_bytes()).hexdigest()
        if actual != expected:
            fail(f"Checksum incorrecto: {filename}")
        count += 1
    if count == 0:
        fail("SHA256SUMS no contiene entradas.")


def main() -> None:
    if len(sys.argv) != 3:
        fail("Uso: integrate-fpk-kernel.py ARTIFACT_DIR DEVICE_TREE_DIR")
    artifact = Path(sys.argv[1]).resolve()
    tree = Path(sys.argv[2]).resolve()
    board = tree / "BoardConfig.mk"
    prebuilt = tree / "prebuilts"

    if not board.is_file():
        fail("No existe BoardConfig.mk en el árbol de dispositivo.")
    verify_checksums(artifact)

    required = [
        artifact / "Image",
        artifact / "s5e8835.dtb",
        artifact / "kernel.release",
        artifact / "source.txt",
        artifact / "modules.order",
        artifact / "modules.load",
        artifact / "modules.load.paths",
        artifact / "modules",
    ]
    missing = [str(item.name) for item in required if not item.exists()]
    if missing:
        fail("Faltan componentes del artefacto FPK: " + ", ".join(missing))

    source = parse_kv(artifact / "source.txt")
    if source.get("android") != "15" or source.get("fpk") != "1" or source.get("ksu") != "0":
        fail("El artefacto no corresponde a FPK v1 Stock para Android 15 sin KernelSU.")
    kernel_release = (artifact / "kernel.release").read_text(encoding="utf-8").strip()
    if not kernel_release or source.get("kernel_release") != kernel_release:
        fail("La versión del kernel no coincide con source.txt.")

    image = (artifact / "Image").read_bytes()
    if len(image) < 60 or image[56:60] != b"ARMd":
        fail("Image no es una imagen ARM64 válida.")
    if not (artifact / "s5e8835.dtb").read_bytes().startswith(bytes.fromhex("d00dfeed")):
        fail("El DTB principal no tiene una cabecera FDT válida.")

    order = [line.strip() for line in (artifact / "modules.order").read_text().splitlines() if line.strip()]
    load = [line.strip() for line in (artifact / "modules.load").read_text().splitlines() if line.strip()]
    paths = [line.strip() for line in (artifact / "modules.load.paths").read_text().splitlines() if line.strip()]
    module_root = artifact / "modules"
    actual_modules = {
        item.relative_to(module_root).as_posix()
        for item in module_root.rglob("*.ko")
        if item.is_file()
    }
    if not order or set(order) != actual_modules:
        fail("modules.order no coincide exactamente con los módulos .ko del artefacto.")
    expected_load = [PurePosixPath(item).name for item in order]
    if paths != order or load != expected_load or len(set(load)) != len(load):
        fail("modules.load / modules.load.paths no coinciden con modules.order.")

    modinfo = shutil.which("modinfo")
    if not modinfo:
        fail("Falta modinfo (paquete kmod) en el runner local.")
    for relative in order:
        module = module_root.joinpath(*PurePosixPath(relative).parts)
        result = subprocess.run(
            [modinfo, "-F", "vermagic", str(module)],
            check=False, capture_output=True, text=True,
        )
        if result.returncode != 0 or not result.stdout.strip():
            fail(f"No se pudo leer vermagic del módulo {relative}.")
        module_release = result.stdout.strip().split()[0]
        if module_release != kernel_release:
            fail(
                f"ABI incompatible en {relative}: vermagic={module_release}, "
                f"kernel.release={kernel_release}"
            )

    board_text = board.read_text(encoding="utf-8")
    required_board_lines = [
        "TARGET_FORCE_PREBUILT_KERNEL := true",
        "TARGET_PREBUILT_KERNEL := $(DEVICE_PATH)/prebuilts/kernel",
        "TARGET_PREBUILT_DTB := $(DEVICE_PATH)/prebuilts/dtb.img",
        "BOARD_PREBUILT_DTBOIMAGE := $(DEVICE_PATH)/prebuilts/dtbo.img",
    ]
    for line in required_board_lines:
        if line not in board_text:
            fail(f"BoardConfig.mk no contiene la configuración esperada: {line}")
    dtbo_image = prebuilt / "dtbo.img"
    if not dtbo_image.is_file() or dtbo_image.stat().st_size == 0:
        fail("Falta el dtbo.img original del árbol de dispositivo.")
    if not any((artifact / "dtbo").glob("*.dtbo")):
        fail("El artefacto no contiene los DTBO individuales compilados.")

    prebuilt.mkdir(parents=True, exist_ok=True)
    shutil.copy2(artifact / "Image", prebuilt / "kernel")
    shutil.copy2(artifact / "s5e8835.dtb", prebuilt / "dtb.img")

    destination_modules = prebuilt / "modules"
    shutil.rmtree(destination_modules, ignore_errors=True)
    shutil.copytree(module_root, destination_modules)
    for filename in ("modules.order", "modules.load", "modules.load.paths", "kernel.release"):
        shutil.copy2(artifact / filename, prebuilt / filename)

    metadata = prebuilt / "fpk-kernel-metadata"
    shutil.rmtree(metadata, ignore_errors=True)
    metadata.mkdir(parents=True)
    for filename in ("source.txt", "kernel-build-run.json", "SHA256SUMS", "native-stack.txt", "compiler.txt"):
        source_file = artifact / filename
        if source_file.is_file():
            shutil.copy2(source_file, metadata / filename)
    shutil.copytree(artifact / "dtbo", metadata / "dtbo", dirs_exist_ok=True)

    modules_mk = prebuilt / "fpk-kernel-modules.mk"
    modules_mk.write_text(
        "# Generated by ROM Builder from the verified FPK kernel artifact.\n"
        "A35X_FPK_KERNEL_MODULE_ROOT := $(DEVICE_PATH)/prebuilts/modules\n"
        "BOARD_VENDOR_KERNEL_MODULES += $(shell find $(A35X_FPK_KERNEL_MODULE_ROOT) -type f -name '*.ko' | sort)\n"
        "BOARD_VENDOR_KERNEL_MODULES_LOAD += $(strip $(shell cat $(DEVICE_PATH)/prebuilts/modules.load))\n",
        encoding="utf-8",
    )
    include_line = "include $(DEVICE_PATH)/prebuilts/fpk-kernel-modules.mk"
    if include_line not in board_text:
        board.write_text(board_text.rstrip() + "\n\n# FPK source-kernel modules for vendor_dlkm.\n" + include_line + "\n", encoding="utf-8")

    provenance = {
        "kernel_release": kernel_release,
        "android": source["android"],
        "fpk": source["fpk"],
        "ksu": source["ksu"],
        "module_count": str(len(order)),
        "dtbo_image": "retained from the A35X device-tree firmware baseline; individual compiled DTBOs are archived for review",
    }
    (prebuilt / "fpk-kernel-integration.txt").write_text(
        "".join(f"{key}={value}\n" for key, value in provenance.items()),
        encoding="utf-8",
    )
    print(f"FPK kernel integrado en el workspace: {kernel_release}; {len(order)} módulos.")
    print("DTBO.img original conservado; no se fabricó una imagen DTBO concatenando overlays.")


if __name__ == "__main__":
    main()
