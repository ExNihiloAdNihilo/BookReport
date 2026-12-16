"""The one place that talks to the local model (Ollama on this machine)."""

import json
import urllib.request

URL = "http://127.0.0.1:11434/api/generate"
EMBED_URL = "http://127.0.0.1:11434/api/embed"


def embed(model, texts):
    """One vector per text. A text too long for the model is an error, not cut short."""
    body = {"model": model, "input": texts, "truncate": False}
    request = urllib.request.Request(EMBED_URL, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=900) as reply:
        return json.load(reply)["embeddings"]


def generate(model, prompt, schema=None, **options):
    body = {"model": model, "prompt": prompt, "stream": False,
            "options": {"num_ctx": 4096, **options}}
    if schema:
        body["format"] = schema
    if model.startswith("qwen3"):
        body["think"] = False
    request = urllib.request.Request(URL, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=900) as reply:
        return json.load(reply)["response"].strip()
