"""What an installed copy needs: its own settings folder, the bundled protocol files, one version."""

import json
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dreame_mcp import __version__, client, paths
from dreame_mcp.request_log import install_request_log

ROOT = Path(__file__).resolve().parent.parent


def test_checkout_uses_the_repo_env(monkeypatch, tmp_path):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(paths, "_ROOT", tmp_path)
    assert paths.env_file() == tmp_path / ".env"


def test_installed_copy_uses_the_user_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "_ROOT", tmp_path / "bundle")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert paths.env_file() == tmp_path / "local" / "dreame-mcp" / ".env"


def test_frozen_app_never_writes_beside_its_code(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("", encoding="utf-8")
    monkeypatch.setattr(paths, "_ROOT", tmp_path)
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert paths.env_file() == tmp_path / "local" / "dreame-mcp" / ".env"


def test_bundled_protocol_is_found_without_a_clone(monkeypatch, tmp_path):
    ref = tmp_path / "tasshack_ref"
    dreame = ref / "custom_components" / "dreame_vacuum" / "dreame"
    dreame.mkdir(parents=True)
    (dreame / "protocol.py").write_text("class DreameVacuumDreameHomeCloudProtocol: ...", encoding="utf-8")
    monkeypatch.setattr(client, "_REF_CANDIDATES", [tmp_path / "no-clone-here", ref])
    assert client._resolve_ref_dir(tmp_path / "missing") == ref


def test_request_log_counts_api_calls_but_not_itself():
    app = FastAPI()
    install_request_log(app)

    @app.get("/api/ping")
    async def ping():
        return {}

    with TestClient(app) as http:
        http.get("/api/ping?secret=1")
        http.get("/other")
        http.get("/api/v1/request-log")
        body = http.get("/api/v1/request-log").json()
    assert body["count"] == 1
    assert body["requests"][0]["path"] == "/api/ping"


def test_one_version_everywhere():
    def toml_version(name):
        return re.search(r'(?m)^version = "(.+)"', (ROOT / name).read_text(encoding="utf-8")).group(1)

    def json_version(name):
        return json.loads((ROOT / name).read_text(encoding="utf-8"))["version"]

    found = {name: toml_version(name) for name in ("pyproject.toml", "mcpb/pyproject.toml", "native/Cargo.toml")}
    names = ("manifest.json", "mcpb/manifest.json", "native/tauri.conf.json", "glama.json")
    found |= {name: json_version(name) for name in names}
    assert set(found.values()) == {__version__}, found


def test_bundle_has_the_same_dependencies():
    def dependencies(name):
        text = (ROOT / name).read_text(encoding="utf-8")
        return re.findall(r'(?m)^    "(.+?)"', re.search(r"(?s)\ndependencies = \[(.*?)\n\]", text).group(1))

    assert dependencies("mcpb/pyproject.toml") == dependencies("pyproject.toml")
