"""Minimal blocking client for a local Ollama server (call from worker threads)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from typing import Callable

import requests

from simpledislexic import config
from simpledislexic.i18n import tr


class AIError(Exception):
    pass


class OllamaClient:
    def __init__(self, base_url: str = config.OLLAMA_URL, session: requests.Session | None = None):
        self.base_url = base_url.rstrip("/")
        self.http = session or requests.Session()
        self._process: subprocess.Popen | None = None

    # ---------- server lifecycle ----------
    @staticmethod
    def installed() -> bool:
        return shutil.which("ollama") is not None

    def running(self) -> bool:
        try:
            return self.http.get(f"{self.base_url}/api/version", timeout=2).status_code == 200
        except requests.RequestException:
            return False

    def start(self, wait_seconds: float = 15.0) -> None:
        """Start `ollama serve` if no server answers. Only servers started here
        are ever stopped by :meth:`stop_if_owned`."""
        if self.running():
            return
        exe = shutil.which("ollama")
        if exe is None:
            raise AIError("Ollama is not installed. Install it from https://ollama.com "
                          "to use AI features.")
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
        self._process = subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, creationflags=flags)
        import time
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if self.running():
                return
            if self._process.poll() is not None:
                break
            time.sleep(0.3)
        raise AIError(tr("The local AI server did not start."))

    def stop_if_owned(self) -> None:
        proc, self._process = self._process, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    @property
    def owns_server(self) -> bool:
        return self._process is not None and self._process.poll() is None

    # ---------- models ----------
    def models(self) -> list[str]:
        try:
            resp = self.http.get(f"{self.base_url}/api/tags", timeout=5)
            resp.raise_for_status()
            return [m["name"] for m in resp.json().get("models", [])]
        except (requests.RequestException, ValueError, KeyError) as exc:
            raise AIError(tr("Could not list AI models: {error}", error=exc)) from exc

    def has_model(self, model: str) -> bool:
        names = self.models()
        want = model if ":" in model else f"{model}:latest"
        return want in names or model in names

    def pull(self, model: str, progress: Callable[[float, str], None] | None = None,
             cancelled: Callable[[], bool] = lambda: False) -> None:
        try:
            with self.http.post(f"{self.base_url}/api/pull", json={"model": model},
                                stream=True, timeout=(10, 600)) as resp:
                if resp.status_code != 200:
                    raise AIError(tr("Model download failed (HTTP {status}).", status=resp.status_code))
                for line in resp.iter_lines():
                    if cancelled():
                        raise AIError(tr("Model download cancelled."))
                    if not line:
                        continue
                    msg = json.loads(line)
                    if "error" in msg:
                        raise AIError(str(msg["error"]))
                    if progress:
                        total, done = msg.get("total") or 0, msg.get("completed") or 0
                        progress(done / total if total else 0.0, str(msg.get("status", "")))
        except (requests.RequestException, ValueError) as exc:
            raise AIError(tr("Model download failed: {error}", error=exc)) from exc

    # ---------- inference ----------
    def generate(self, model: str, prompt: str, system: str = "",
                 keep_alive: str | int = 0, timeout: float = 120) -> str:
        body = {"model": model, "prompt": prompt, "system": system, "stream": False,
                "keep_alive": keep_alive,
                "options": {"temperature": 0.2, "num_predict": 400}}
        try:
            resp = self.http.post(f"{self.base_url}/api/generate", json=body, timeout=timeout)
        except requests.RequestException as exc:
            raise AIError(tr("The local AI did not answer: {error}", error=exc)) from exc
        if resp.status_code == 404:
            raise AIError(tr("The AI model “{model}” is not installed yet.", model=model))
        if resp.status_code != 200:
            raise AIError(tr("Local AI error (HTTP {status}).", status=resp.status_code))
        try:
            return str(resp.json()["response"]).strip()
        except (ValueError, KeyError) as exc:
            raise AIError(tr("The local AI sent an unexpected reply.")) from exc

    def preload(self, model: str, keep_alive: str | int) -> None:
        """Load the model into memory without generating anything."""
        try:
            self.http.post(f"{self.base_url}/api/generate",
                           json={"model": model, "keep_alive": keep_alive}, timeout=120)
        except requests.RequestException:
            pass

    def unload(self, model: str) -> None:
        """Free the model's memory right away."""
        try:
            self.http.post(f"{self.base_url}/api/generate",
                           json={"model": model, "keep_alive": 0}, timeout=10)
        except requests.RequestException:
            pass
