"""Shows how the agent worked, calculated from the stored run record. Uses no AI and no network. See agents/README.md.

Runs on the owner's computer with any Python from 3.12 on, without extra packages.
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

RUNS = Path(__file__).resolve().parents[2] / "agent-runs"
LONGEST_REASON = 300


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def record(folder: Path) -> list[dict]:
    lines = []
    for line in (folder / "run.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            lines.append(json.loads(line))
        except ValueError:
            # The last line of a run that was stopped while it wrote.
            continue
    return lines


def sent_back(lines: list[dict]) -> list[str]:
    reasons = []
    for line in lines:
        if line["result"].startswith("WrongAnswer: "):
            why = line["result"].removeprefix("WrongAnswer: ")
        elif line["step"] == "check" and line["result"] == "sent back":
            why = "; ".join(line["problems"])
        elif line["step"] == "review" and line["result"] == "disproved":
            why = f"disproved, {line.get('reason') or 'reason not recorded'}"
        else:
            continue
        why = " ".join(why.split())
        reasons.append(f"{line.get('case') or 'Round ' + str(line['round'])}: {why[:LONGEST_REASON]}{' (cut)' if len(why) > LONGEST_REASON else ''}")
    return reasons


def calculate(folder: Path) -> dict:
    """The numbers of one record. None means that the record does not know."""
    lines = record(folder)
    end = next((line for line in lines if line["step"] == "end"), {})
    ai, limits = end.get("ai", {}), end.get("limits", {})
    # A step that was refused before its call has no time.
    steps = [line for line in lines if "seconds" in line]
    # A run with several failures also counts the calls of its analyses.
    every = steps + [step for inner in analyses(folder) for step in calculate(inner)["steps"]]
    tokens = [line["tokens"] for line in every if line["tokens"]]
    checks = [line for line in lines if line["step"] == "check" and "case" not in line]
    causes = read(folder / "result.json").get("causes") or [None]
    draft = next((read(folder / name / "finding.json") for name in ("draft", "refused") if (folder / name).is_dir()), {})
    rounds = max((line.get("round", 0) for line in lines), default=0)
    seconds = ai.get("durationSeconds", sum(line["seconds"] for line in every))
    cost = sum(line["costUsd"] or 0 for line in every)
    used = {"rounds": rounds, "seconds": seconds, "costUsd": cost}
    return {
        "at": next((line["at"] for line in lines if "at" in line), None),
        "result": end.get("result", "not finished"),
        "reason": end.get("reason"),
        "leading": causes[0] and f"{causes[0]['route'].replace('-', ' ')}, {causes[0].get('confidence', 'not checked')}",
        "rounds": rounds,
        "calls": len(every),
        "searches": None if any("searches" not in line for line in checks) else sum(line["searches"] for line in checks),
        "sentBack": sent_back(lines),
        "steps": steps,
        "seconds": seconds,
        "costUsd": cost,
        # A call that was ended reports no cost.
        "unknownCosts": sum(line["costUsd"] is None for line in every),
        "tokens": {
            "input": sum(entry.get(name) or 0 for entry in tokens for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            "cached": sum(entry.get("cache_read_input_tokens") or 0 for entry in tokens),
            "output": sum(entry.get("output_tokens") or 0 for entry in tokens),
        },
        "limits": {name: limit for name, limit in limits.items() if limit is not None},
        "left": {name: max(0, limit - used[name]) for name, limit in limits.items() if limit is not None},
        "notRead": sum(draft["notRead"].values()) if "notRead" in draft else None,
        "model": ai.get("model"),
        "provider": ai.get("provider"),
        "thinking": ai.get("thinking"),
        "costFrom": ai.get("costFrom"),
        "instructions": ai.get("instructions"),
        "tests": dict(Counter(line["result"] for line in lines if line["step"] == "test")),
        "cases": {line["case"]: line.get("finding") for line in lines if line["step"] == "test"},
        "answers": [line for line in lines if line["step"] == "answer"],
    }


def analyses(folder: Path) -> list[Path]:
    """The full analyses inside a run with several failures."""
    return sorted(path.parent for path in folder.glob("F-*/run.jsonl"))


def money(found: dict) -> str:
    return f"{'at least ' if found['unknownCosts'] else ''}${found['costUsd']:.2f}"


def decisions(answers: list[dict]) -> str:
    # The button had this name at first, and the records keep it.
    names = {"keep-private": "Cancel"}
    texts = [f"{names.get(line['result'], line['result'].replace('-', ' ').capitalize())}{'' if line.get('done', True) else ', not carried out'}"
             f"{' (' + line['finding'] + ')' if line.get('finding') else ''}, {line['at'][:16].replace('T', ' ')}" for line in answers]  # fmt: skip
    return f"Your answers: {'; '.join(texts) or 'none recorded'}"


def step_lines(found: dict) -> list[str]:
    return [f"- {step['step']}{f', round {step["round"]}' if step['round'] else ''}: {step['seconds']:.1f} s, "
            f"{'cost not known' if step['costUsd'] is None else '$' + format(step['costUsd'], '.2f')}" for step in found["steps"]]  # fmt: skip


def left(found: dict) -> str:
    names = {"rounds": lambda rest, limit: f"{rest} of {limit} rounds", "seconds": lambda rest, limit: f"{rest / 60:.1f} of {limit / 60:.1f} minutes",
             "costUsd": lambda rest, limit: f"${rest:.2f} of ${limit:.2f}"}  # fmt: skip
    return f"Left of the limits: {', '.join(names[name](value, found['limits'][name]) for name, value in found['left'].items()) or 'not recorded'}"


def describe(found: dict) -> list[str]:
    def known(value, unknown="not recorded"):
        return unknown if value is None else value

    tokens = found["tokens"]
    return [
        f"Result: {found['result']}{'. ' + found['reason'] if found['reason'] else ''}",
        f"Leading cause: {known(found['leading'], 'none')}",
        f"Rounds: {found['rounds']}. Model calls: {found['calls']}. Extra searches: {known(found['searches'])}",
        f"Time: {found['seconds']:.1f} s. Cost: {money(found)}",
        *step_lines(found),
        f"Tokens: {tokens['input']:,} in, of these {tokens['cached']:,} from the cache, and {tokens['output']:,} out",
        left(found),
        f"Lines not read: {known(found['notRead'])}",
        *([f"Sent back: {len(found['sentBack'])}", *(f"- {reason}" for reason in found["sentBack"])] if found["sentBack"] else ["Sent back: nothing"]),
        f"Provider: {known(found['provider'])}. Thinking level: {known(found['thinking'])}. Cost: {known(found['costFrom'])}",
        f"Model: {known(found['model'])}. Instructions: {known(found['instructions'])}",
    ]  # fmt: skip


def report(runs: Path, finding: str | None = None) -> str | None:
    """The last analysis, or the newest one of this finding. None if there is none."""
    # The names start with the time.
    for output in sorted((path.parent for path in runs.glob("*/output/run.jsonl")), key=lambda path: path.parent.name, reverse=True):
        whole = calculate(output)
        inner = {path.name: path for path in analyses(output)}
        own = read(output / "draft" / "finding.json").get("id")
        if finding and finding not in (own, *inner):
            continue
        parts = [f"Analysis of {(whole['at'] or 'an unknown time')[:16].replace('T', ' ')} UTC"]
        # A record with tests, or one that stopped before its first analysis was done, belongs to a run of the watcher.
        if whole["tests"] or inner:
            counts = [whole["tests"].get(name, 0) for name in ("analysed", "same cause", "not analysed")]
            text = "New text only, without a new analysis" if whole["tests"].get("new text") else f"Tests: {counts[0]} with a full analysis, {counts[1]} with the same cause, {counts[2]} not analysed"
            total = f"Whole run: {whole['result']}{'. ' + whole['reason'] if whole['reason'] else ''}. {whole['calls']} calls, {whole['seconds']:.1f} s, {money(whole)}"
            back = [f"Sent back before an analysis:\n- {'\n- '.join(whole['sentBack'])}"] if whole["sentBack"] else []
            parts.append("\n".join([text, total, *step_lines(whole), left(whole), *back]))
            for name, path in inner.items():
                if finding in (None, name):
                    cases = ", ".join(case for case, place in whole["cases"].items() if place == name)
                    parts.append("\n".join([f"{name}{f' ({cases})' if cases else ''}", *describe(calculate(path))]))
        else:
            parts.append("\n".join([*([own] if own else []), *describe(whole)]))
        parts.append(decisions([line for line in whole["answers"] if not finding or line.get("finding") in (None, finding)]))
        return "\n\n".join(parts)
    return None


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Shows how the root cause agent worked.")
    parser.add_argument("finding", nargs="?", help="for example F-003; without it, the last analysis")
    options = parser.parse_args(arguments)
    if options.finding and not re.fullmatch(r"F-\d+", options.finding):
        print("Refused: Use a name like F-003")
        return 2
    print(report(RUNS, options.finding) or f"No analysis of {options.finding or 'any finding'} is stored on this computer")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
