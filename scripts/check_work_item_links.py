"""Rejects words in front of AB#<id>: Azure Boards reads "Fixes AB#12" as an order to close the bug.

Usage: python3 check_work_item_links.py < text
"""
import json
import re
import sys


def find_state_changes(text: str) -> list[str]:
    lines = re.split(r"\r?\n", text)
    return [line for line in lines if re.search(r"AB#\d", line, re.IGNORECASE) and not re.match(r"\s*(- )?AB#\d+(?!.*AB#\d)", line, re.IGNORECASE)]


def main() -> int:
    found = find_state_changes(sys.stdin.buffer.read().decode(errors="replace"))
    for line in found:
        print(f'Write only "AB#<id>" at the start of a line: {json.dumps(line)}', file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
