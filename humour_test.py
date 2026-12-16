"""Stage 0: run prompts/bridge.md on each thread with each local model."""

import argparse
import json
import pathlib
import re
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
URL = "http://127.0.0.1:11434/api/generate"
OPTIONS = {"num_ctx": 4096, "temperature": 0.8, "seed": 23, "num_predict": 600}


def generate(model, prompt):
    body = {"model": model, "prompt": prompt, "stream": False, "options": OPTIONS}
    if model.startswith("qwen3"):
        body["think"] = False
    request = urllib.request.Request(URL, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=900) as reply:
        return json.load(reply)["response"].strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cards", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--models", nargs="+", default=["qwen3:8b", "llama3.1:8b"])
    parser.add_argument("--prompt", type=pathlib.Path, default=HERE / "prompts" / "bridge.md")
    parser.add_argument("--threads", type=pathlib.Path, default=HERE / "examples" / "threads")
    parser.add_argument("--examples", type=pathlib.Path, help="replies the person liked")
    args = parser.parse_args()

    template = args.prompt.read_text(encoding="utf-8")
    examples = args.examples.read_text(encoding="utf-8").strip() if args.examples else ""
    template = template[template.index("## Instruction"):]
    text = args.cards.read_text(encoding="utf-8")
    # Cards start at the first "## "; the review marks are not for the model.
    cards = re.sub(r" \| sure:.*", "", text[text.index("## "):]).strip()
    args.out.mkdir(parents=True, exist_ok=True)

    for model in args.models:
        for thread in sorted(args.threads.glob("*.txt")):
            prompt = template.replace("{EXAMPLES}", examples).replace("{CARDS}", cards).replace(
                "{THREAD}", thread.read_text(encoding="utf-8"))
            started = time.monotonic()
            answer = generate(model, prompt)
            seconds = time.monotonic() - started
            path = args.out / f"{model.replace(':', '-')}--{thread.stem}.txt"
            path.write_text(answer + "\n", encoding="utf-8")
            print(f"=== {model} / {thread.stem} ({seconds:.0f} s)\n{answer}\n", flush=True)


if __name__ == "__main__":
    main()
