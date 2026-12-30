#!/usr/bin/env python3
"""Generate repo local_manifests/roomservice.xml from pinned ROM Builder config."""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def project_name(repository: str) -> str:
    parsed = urlparse(repository)
    if parsed.netloc != "github.com":
        fail(f"Unsupported Git repository host: {parsed.netloc}")
    name = parsed.path.strip("/")
    if name.endswith(".git"):
        name = name[:-4]
    if name.count("/") != 1:
        fail(f"Invalid GitHub repository URL: {repository}")
    return name


def main() -> None:
    if len(sys.argv) != 2:
        fail("Usage: generate-local-manifest.py OUTPUT_XML")
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config/rom-builder.defaults.json").read_text(encoding="utf-8"))
    manifest = ET.Element("manifest")
    ET.SubElement(manifest, "remote", {"name": "github", "fetch": "https://github.com/"})
    ET.SubElement(manifest, "project", {
        "name": project_name(config["device_tree"]["repository"]),
        "path": "device/samsung/a35x",
        "remote": "github",
        "revision": config["device_tree"]["revision"],
    })
    ET.SubElement(manifest, "project", {
        "name": project_name(config["vendor_tree"]["repository"]),
        "path": "vendor/samsung/a35x",
        "remote": "github",
        "revision": config["vendor_tree"]["revision"],
    })
    ET.indent(manifest, space="  ")
    output = Path(sys.argv[1]).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(manifest).write(output, encoding="UTF-8", xml_declaration=True)
    print(f"Generated pinned local manifest: {output}")


if __name__ == "__main__":
    main()
