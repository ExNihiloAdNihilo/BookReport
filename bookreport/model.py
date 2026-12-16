"""The one place that talks to the local model (Ollama on this machine)."""

import json
import urllib.request

URL = "http://127.0.0.1:11434/api/generate"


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
