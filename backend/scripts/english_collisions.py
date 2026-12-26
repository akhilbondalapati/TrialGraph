"""Regenerate ENGLISH_COLLISIONS in app/search/entities.py from the current entity set.

The list is the letters-only target aliases of 3-8 letters that are also English words in
/usr/share/dict/words (web2, shipped with macOS), compared case-insensitively. Run it after
`enrich entities` has changed the entity set:

    uv run python scripts/english_collisions.py          # show the diff
    uv run python scripts/english_collisions.py --write  # rewrite the constant
"""

import re
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import text

from app.core.db import session_scope

WORDS = Path("/usr/share/dict/words")
TARGET = Path(__file__).resolve().parents[1] / "app" / "search" / "entities.py"
BLOCK = re.compile(
    r"(# Letters-only target aliases.*?\n)ENGLISH_COLLISIONS = frozenset\(\n.*?\n\)\n", re.S
)


def generate() -> list[str]:
    # case-folded, as for the original list: proper nouns such as "Ada" and "Ron" count too
    words = {w.strip().lower() for w in WORDS.read_text().splitlines() if w.strip()}
    with session_scope() as s:
        aliases = s.execute(
            text(
                "SELECT DISTINCT a.alias_norm FROM entity_aliases a "
                "JOIN entities e ON e.id = a.entity_id "
                "WHERE e.entity_type = 'target' AND a.alias_norm ~ '^[a-z]{3,8}$'"
            )
        ).scalars()
        return sorted(set(aliases) & words)


def main() -> None:
    new = generate()
    src = TARGET.read_text()
    m = BLOCK.search(src)
    if not m:
        sys.exit("ENGLISH_COLLISIONS block not found")
    body_start = m.group(0).index("frozenset(")
    old = set(re.findall(r'"(\w+)"', m.group(0)[body_start:]))
    added, removed = sorted(set(new) - old), sorted(old - set(new))
    print(f"{len(old)} -> {len(new)} words; added {len(added)}, removed {len(removed)}")
    print("added:", " ".join(added) or "-")
    print("removed:", " ".join(removed) or "-")
    if "--write" in sys.argv:
        comment = re.sub(r"generated \d{4}-\d{2}-\d{2}", f"generated {date.today()}", m.group(1))
        body = "".join(f'        "{w}",\n' for w in new)
        block = f"{comment}ENGLISH_COLLISIONS = frozenset(\n    {{\n{body}    }}\n)\n"
        TARGET.write_text(src[: m.start()] + block + src[m.end() :])
        print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()
