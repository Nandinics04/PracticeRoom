import json
import sys

from server import search_question_bank


def main() -> None:
    raw = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    payload = json.loads(raw or "{}")
    print(json.dumps(search_question_bank(payload)))


if __name__ == "__main__":
    main()
