"""The three models of the pilot: SaT on this computer, Gemini on Vertex, Sonnet through Claude Code.

Gemini calls cost money, so each goes through `Budget`: it holds back the most a running call can
cost, and refuses to send anything that could pass the cap. The Google account and project stand
only in the ignored `.env` beside this file (see `.env.example`), because this repository is public.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import httpx
from dotenv import dotenv_values

HERE = Path(__file__).parent
#: USD per million tokens, in and out; thinking counts as output. Read on 26 December 2026.
PRICES = {
    ("gemini-4-argon", False): (4.0, 20.0),
    ("gemini-3.1-pro-preview", False): (2.0, 12.0),
    ("gemini-3.1-pro-preview", True): (1.0, 6.0),
}
FLEX_HEADERS = {
    "X-Vertex-AI-LLM-Request-Type": "shared",
    "X-Vertex-AI-LLM-Shared-Request-Type": "flex",
}
MAX_OUTPUT = 16_000


# ---------- SaT --------------------------------------------------------------------------------


class Sat:
    """`sat-12l-sm`. Its published ONNX file and the same weights on the GPU agree within 0.005."""

    def __init__(self, name: str = "sat-12l-sm", *, stride: int = 256, gpu: bool = True) -> None:
        self.stride = stride
        if not gpu:
            from wtpsplit_lite import SaT as OnnxSaT

            self.sat = cast(Any, OnnxSaT(name, ort_providers=["CPUExecutionProvider"]))
            return
        import torch
        from huggingface_hub import hf_hub_download
        from safetensors.torch import load_file
        from transformers import XLMRobertaConfig, XLMRobertaForTokenClassification
        from wtpsplit_lite import SaT

        self.sat = cast(Any, SaT(name, ort_providers=["CPUExecutionProvider"]))
        if torch.backends.mps.is_available():
            repository = f"segment-any-text/{name}"
            config = XLMRobertaConfig.from_json_file(hf_hub_download(repository, "config.json"))
            config.num_labels = 1
            model = XLMRobertaForTokenClassification(config)
            model.load_state_dict(load_file(hf_hub_download(repository, "model.safetensors")))
            self.sat.model = _OnGpu(model.eval().to("mps"), self.sat.model.config)

    def __call__(self, text: str) -> Any:
        return self.sat.predict_proba(text, stride=self.stride, block_size=512, batch_size=8)


class _OnGpu:
    def __init__(self, model: Any, config: Any) -> None:
        self.model, self.config = model, config

    def __call__(self, input_ids: Any, attention_mask: Any) -> dict[str, Any]:
        import torch

        with torch.no_grad():
            logits = self.model(
                input_ids=torch.tensor(input_ids.astype("int64")).to("mps"),
                attention_mask=torch.tensor(attention_mask.astype("float32")).to("mps"),
            ).logits
        return {"logits": logits.float().cpu().numpy()}


# ---------- Gemini on Vertex -------------------------------------------------------------------


class Refused(SystemExit):
    """Nothing was sent."""


def usd(model: str, flex: bool, usage: dict[str, int]) -> float:
    price_in, price_out = PRICES[model, flex]
    out = usage.get("output", 0) + usage.get("thoughts", 0)
    return (usage.get("prompt", 0) * price_in + out * price_out) / 1e6


class Budget:
    """What was spent, in a file that outlives the run, and what running calls may still cost."""

    def __init__(self, path: Path, cap: float) -> None:
        self.path, self.cap = path, cap
        self.lock = threading.Lock()
        self.held = 0.0
        rows = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        self.spent = sum(json.loads(row)["usd"] for row in rows)

    def hold(self, amount: float) -> None:
        with self.lock:
            if self.spent + self.held + amount > self.cap:
                raise Refused(
                    f"${self.spent:.2f} spent and ${self.held:.2f} running: a call that may cost "
                    f"${amount:.2f} could pass the cap of ${self.cap:.0f}. Nothing was sent."
                )
            self.held += amount

    def settle(self, held: float, row: dict[str, Any] | None) -> None:
        with self.lock:
            self.held -= held
            if row:
                self.spent += row["usd"]
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as out:
                    out.write(json.dumps(row) + "\n")


class Vertex:
    """Ordinary calls, no batch jobs, and only as the account pinned in `.env`."""

    def __init__(self, budget: Budget) -> None:
        import google.auth
        from google.auth.transport.requests import Request

        pin = dotenv_values(HERE / ".env")
        missing = [
            key
            for key in ("VERTEX_ACCOUNT", "VERTEX_PROJECT", "GOOGLE_APPLICATION_CREDENTIALS")
            if not pin.get(key)
        ]
        if missing:
            raise Refused(f"experiments/passage-extraction/.env lacks {', '.join(missing)}")
        self.project = str(pin["VERTEX_PROJECT"])
        path = os.path.expanduser(str(pin["GOOGLE_APPLICATION_CREDENTIALS"]))
        # Without scopes: a narrowed token no longer says whose it is.
        self.credentials, _ = google.auth.load_credentials_from_file(path)
        if getattr(self.credentials, "quota_project_id", None) != self.project:
            raise Refused("the credentials bill another project than the pinned one")
        self.request = Request()
        self.credentials.refresh(self.request)
        self.client = httpx.Client(timeout=600)
        owner = self.client.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"access_token": self.credentials.token},
        ).json()
        if owner.get("email") != pin["VERTEX_ACCOUNT"]:
            raise Refused("the credentials belong to another account than the pinned one")
        self.budget = budget
        self.lock = threading.Lock()

    def _token(self) -> str:
        with self.lock:
            if not self.credentials.valid:
                self.credentials.refresh(self.request)
            return str(self.credentials.token)

    def ask(
        self, *, model: str, flex: bool, system: str, user: str, what: str, attempts: int = 5
    ) -> dict[str, Any]:
        """The reply with its text, usage and cost. A refusal (429, 5xx) is asked again."""
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 1.0,
                "maxOutputTokens": MAX_OUTPUT,
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingLevel": "HIGH"},
            },
        }
        most = usd(model, flex, {"prompt": len(system + user), "output": MAX_OUTPUT})
        refusals: list[int | str] = []
        for attempt in range(attempts):
            self.budget.hold(most)
            row = None
            started = time.monotonic()
            try:
                response = self.client.post(
                    f"https://aiplatform.googleapis.com/v1/projects/{self.project}/locations/"
                    f"global/publishers/google/models/{model}:generateContent",
                    headers={
                        "Authorization": f"Bearer {self._token()}",
                        **(FLEX_HEADERS if flex else {}),
                    },
                    json=body,
                )
                if response.status_code == 200:
                    reply = response.json()
                    meta = reply.get("usageMetadata", {})
                    usage = {
                        "prompt": meta.get("promptTokenCount", 0),
                        "output": meta.get("candidatesTokenCount", 0),
                        "thoughts": meta.get("thoughtsTokenCount", 0),
                    }
                    # Not served as asked: then the normal price applies.
                    cheap = flex and "FLEX" in str(meta.get("trafficType"))
                    row = {
                        "what": what,
                        "model": model,
                        "flex": cheap,
                        **usage,
                        "usd": round(usd(model, cheap, usage), 6),
                    }
                    parts = (reply.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                    return {
                        "text": "".join(p.get("text", "") for p in parts if not p.get("thought")),
                        "model": reply.get("modelVersion", model),
                        "usage": usage,
                        "flex": cheap,
                        "usd": row["usd"],
                        "seconds": round(time.monotonic() - started, 1),
                        "refusals": refusals,
                    }
                refusals.append(response.status_code)
                if response.status_code not in (429, 500, 503, 504):
                    message = response.text.replace(self.project, "PROJECT")[:200]
                    return {"error": f"{response.status_code}: {message}", "refusals": refusals}
            except httpx.HTTPError as error:
                refusals.append(type(error).__name__)
            finally:
                self.budget.settle(most, row)
            time.sleep(min(60, 5 * 2**attempt))
        return {"error": "refused every time", "refusals": refusals}


# ---------- Sonnet -----------------------------------------------------------------------------


def ask_claude(prompt: Path, text: str, *, model: str, effort: str) -> dict[str, Any]:
    """One call of Claude Code with nothing but this prompt: no tools, settings or project files."""
    with tempfile.TemporaryDirectory() as empty:
        done = subprocess.run(
            ["claude", "-p", "--model", model, "--effort", effort]
            + ["--system-prompt-file", str(prompt), "--tools", "", "--strict-mcp-config"]
            + ["--setting-sources", "", "--no-session-persistence", "--output-format", "json"],
            input=text,
            capture_output=True,
            text=True,
            cwd=empty,
            timeout=900,
        )
    if done.returncode:
        raise RuntimeError((done.stderr or done.stdout).strip()[:300])
    return json.loads(done.stdout)


def json_lines(text: str) -> list[dict[str, Any]]:
    """The objects in a reply that has one per line. Lines that cannot be read are left out."""
    rows: Sequence[str] = [line.strip().strip("`") for line in text.splitlines()]
    found = []
    for row in rows:
        if row.startswith("{"):
            try:
                found.append(json.loads(row))
            except json.JSONDecodeError:
                continue
    return found
