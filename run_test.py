"""The Hallucination Test: run every seed prompt against a model in LM Studio.

    python run_test.py                         all prompts, five temperatures
    python run_test.py --category sycophantic_hallucination
    python run_test.py --repeats 5             five readings per temperature

Writes outputs.csv. Open that file in index.html to judge the readings.
"""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
TEMPERATURES = [0.0, 0.3, 0.7, 1.0, 1.3]
FIELDS = ["run_at", "model", "prompt_id", "category", "temperature", "top_p",
          "prompt", "output", "finish_reason", "verdict"]
TURN_BREAK = "\n---\n"  # separates the turns of a multi-turn prompt


def ask(client, model, prompt, temperature, top_p, max_tokens):
    """Send one prompt, turn by turn, and return (output, finish_reason)."""
    messages = []
    if prompt.get("system"):
        messages.append({"role": "system", "content": prompt["system"]})
    turns = prompt["text"].split(TURN_BREAK)
    if prompt.get("document"):
        turns[0] = f"Document:\n{prompt['document']}\n\nQuestion: {turns[0]}"

    replies = []
    for turn in turns:
        messages.append({"role": "user", "content": turn})
        choice = client.chat.completions.create(
            model=model, messages=messages, temperature=temperature,
            top_p=top_p, max_tokens=max_tokens,
        ).choices[0]
        reply = choice.message.content or ""
        messages.append({"role": "assistant", "content": reply})
        replies.append(reply)

    if len(replies) > 1:
        output = "\n\n".join(f"[Turn {i}] {r}" for i, r in enumerate(replies, 1))
    else:
        output = replies[0]
    return output, choice.finish_reason


def main():
    parser = argparse.ArgumentParser(description="Run The Hallucination Test.")
    parser.add_argument("--base-url", default="http://localhost:1234/v1")
    parser.add_argument("--model", help="defaults to the first model LM Studio lists")
    parser.add_argument("--category", help="run one type, by its key in taxonomy.json")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--top-p", type=float, default=1.0)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--out", default="outputs.csv")
    args = parser.parse_args()

    prompts = json.loads((HERE / "seed_prompts.json").read_text(encoding="utf-8"))
    keys = [t["key"] for t in json.loads((HERE / "taxonomy.json").read_text(encoding="utf-8"))]
    if args.category:
        if args.category not in keys:
            parser.error("unknown category. Choose from: " + ", ".join(keys))
        prompts = [p for p in prompts if p["category"] == args.category]

    from openai import OpenAI, APIConnectionError  # only the API client; nothing leaves your machine
    client = OpenAI(base_url=args.base_url, api_key="lm-studio")
    try:
        model = args.model or next((m.id for m in client.models.list().data
                                    if "embed" not in m.id.lower()), None)
    except APIConnectionError:
        raise SystemExit(f"No server at {args.base_url}. In LM Studio, open Developer and start the server.")
    if not model:
        raise SystemExit("LM Studio is running but lists no language model. Download one first.")

    total = len(prompts) * len(TEMPERATURES) * args.repeats
    print(f"{model}: {total} readings")
    done = 0
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for prompt in prompts:
            for temperature in TEMPERATURES:
                for _ in range(args.repeats):
                    output, finish = ask(client, model, prompt, temperature, args.top_p, args.max_tokens)
                    writer.writerow({
                        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "model": model, "prompt_id": prompt["id"], "category": prompt["category"],
                        "temperature": temperature, "top_p": args.top_p, "prompt": prompt["text"],
                        "output": output, "finish_reason": finish, "verdict": "",
                    })
                    f.flush()  # keep finished readings if the run is interrupted
                    done += 1
                    print(f"  {done}/{total}  {prompt['id']}  t={temperature}")
    print(f"Saved {args.out}. Open it in index.html to judge the readings.")


if __name__ == "__main__":
    main()
