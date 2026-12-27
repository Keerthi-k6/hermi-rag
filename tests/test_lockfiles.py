"""Lockfiles must install from public registries only."""

import re
from pathlib import Path


def hosts(path: str) -> set[str]:
    return set(re.findall(r"https?://([^/\"]+)", Path(path).read_text(encoding="utf-8")))


def test_python_packages_come_from_pypi() -> None:
    assert hosts("uv.lock") == {"pypi.org", "files.pythonhosted.org"}


def test_npm_packages_come_from_the_public_registry() -> None:
    resolved = re.findall(r'"resolved": "https://([^/]+)', Path("frontend/package-lock.json").read_text())
    assert set(resolved) == {"registry.npmjs.org"}
