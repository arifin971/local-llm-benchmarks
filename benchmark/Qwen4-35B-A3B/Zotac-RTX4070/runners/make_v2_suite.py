#!/usr/bin/env python3
"""Generate suite_v2 prompts + answer key (single source for RET2/SQL2 data)."""
import json, os
from pathlib import Path

# Path-parameterized copy for publication. BASE is the directory under which suite_v2/ is written.
BASE = Path(os.environ.get("V2_BASE", "."))
OUT = BASE / "suite_v2" / "prompts"
OUT.mkdir(parents=True, exist_ok=True)

COD2 = """You will write a small Python module. Output ONLY one fenced python code block (```python ... ```) containing the complete module. No explanations.

Implement exactly these two functions:

1) parse_cents(text: str) -> int
Parse a money amount string into integer cents.
- Leading/trailing whitespace is ignored.
- An optional leading '-' sign negates the amount (it appears before an optional '$': "-$12.00" is valid; "$-12.00" is NOT required to be valid).
- An optional '$' may appear (after the optional sign).
- Digits with optional thousands separators (commas) and an optional fractional part.
- Examples: "$1,234.56" -> 123456; "-$12.00" -> -1200; "12.5" -> 1250; "12" -> 1200; "0" -> 0; "  $3.07 " -> 307.
- Raise ValueError for invalid input: empty/whitespace-only, no digits, letters anywhere, more than one '.', a lone '$' or '-', or a fractional part with more than 2 digits (raise ValueError rather than rounding).

2) summarize(entries: list[tuple[str, str]]) -> dict
entries is a list of (category, amount_text) pairs; amount_text is parsed with parse_cents.
Return a dict with exactly these keys:
- "total_cents": sum of all parsed amounts (int)
- "by_category": dict mapping each category to its total cents (int); categories with a zero net total are still included if they appear
- "count": number of entries (int)
- "largest_category": category with the greatest total; ties are broken by earliest first appearance in entries; None if entries is empty
- "negative_count": number of entries whose parsed amount is < 0 (int)

The module must be self-contained (standard library only) and importable without side effects.
"""

SQL2 = """Write ONE SQL query (SQLite dialect) that answers the question below. Output ONLY the SQL statement. No explanations, no markdown fences.

Database schema:
CREATE TABLE artists (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE tracks (id INTEGER PRIMARY KEY, artist_id INTEGER REFERENCES artists(id), title TEXT, price_cents INTEGER, active INTEGER);

Data:
INSERT INTO artists VALUES (1,'Nova Reyes'),(2,'Kite Parade'),(3,'Moss & Pine'),(4,'Glacier Club'),(5,'Paper Satellites');
INSERT INTO tracks VALUES (1,1,'Aurora',499,1),(2,1,'Bloom',299,1),(3,1,'Comet',199,0),(4,2,'Drift',899,1),(5,2,'Ember',101,1),(6,2,'Fable',250,1),(7,3,'Grove',750,1),(8,3,'Harbor',750,1),(9,4,'Icecap',1200,1),(10,4,'Juniper',100,1),(11,4,'Kite',100,0),(12,5,'Lagoon',600,0),(13,5,'Meadow',600,0),(14,1,'Lumen',2,1);

Question: For each artist who has at least 2 active tracks (active = 1), return the artist name, the total price_cents summed over that artist's ACTIVE tracks, and the count of active tracks.
Return exactly three columns in this order: name, total_cents, n_tracks.
Order rows by total_cents descending, then name ascending.
"""

FE2 = """Build a small single-page web app. Output exactly one file block in this format and nothing else:

===FILE: index.html ===
<complete HTML document with inline <style> and inline <script>; no external resources>
===END FILE===

Requirements:
- Title heading <h1>Plant Care Tracker</h1>.
- Use exactly this data array in your script (same names, order, values):
  const PLANTS = [
    {name:"Boston Fern", waterDays:3, light:"Low"},
    {name:"Golden Pothos", waterDays:7, light:"Medium"},
    {name:"Monstera Deliciosa", waterDays:10, light:"Bright"},
    {name:"Snake Plant", waterDays:14, light:"Low"},
    {name:"Fiddle Leaf Fig", waterDays:9, light:"Bright"},
    {name:"Peace Lily", waterDays:5, light:"Medium"}
  ];
- Render the currently visible plants as <li> items inside a <ul>. Each <li> must show the plant name and the text "Every N days" where N is that plant's waterDays.
- A search input with placeholder "Search plants" filters plants by case-insensitive substring match on the name.
- A <select> light filter with options "All", "Low", "Medium", "Bright" filters by exact light value ("All" shows every plant). Search and light filters combine (both apply).
- A count line with_dash exactly the text formats "Showing 6 plants" (update the number as filters change).
- Clicking a plant <li> toggles a details line for that plant containing the exact text "Water in N days" where N is its waterDays value. Clicking again hides it.
- Filtering re-renders the list. Clearing the search box restores plants (subject to the light filter).
- Keep it dependency-free vanilla HTML/CSS/JS. The page must load without console errors.
"""

# fix accidental token in FE2 count-line requirement
FE2 = FE2.replace("with_dash exactly", "with")

# --- RET2 from carrier records ---
carrier = Path(os.environ.get("V2_CARRIER", "carrier_180k.txt")).read_text(encoding="utf-8")
body = carrier.split("\nQuestion:")[0]
EARLY = "V2-EMBER-4821-XQ"
MID = "V2-MID-7733-KP"
LATE = "V2-COBALT-9034-ZM"
body = body.replace("EMBER-7Q4M-91XK", EARLY).replace("COBALT-3N8P-62VF", LATE)
half_nl = body.find("\n", len(body) // 2)
body = body[: half_nl + 1] + f"MIDPOINT_MARKER={MID}\n" + body[half_nl + 1:]
RET2 = body + ("\n\nQUESTION: Return only JSON with keys early,mid,late giving the three marker values exactly as written in the document "
               "(the EARLY_CODE= value near the start, the MIDPOINT_MARKER= value in the middle, and the LATE_CODE= value near the end). "
               "Output only the JSON object, nothing else.")

(OUT / "COD2.txt").write_text(COD2, encoding="utf-8")
(OUT / "SQL2.txt").write_text(SQL2, encoding="utf-8")
(OUT / "FE2.txt").write_text(FE2, encoding="utf-8")
(OUT / "RET2.txt").write_text(RET2, encoding="utf-8")
key = {"COD2": "validators/validate_v2.py cod2", "SQL2": "validators/validate_v2.py sql2",
       "RET2": {"early": EARLY, "mid": MID, "late": LATE}, "FE2": "validators/validate_v2_frontend.py"}
(BASE / "suite_v2" / "ANSWER_KEY.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
print("WROTE", OUT)
print("RET2 chars", len(RET2), "earlycount", RET2.count(EARLY), "midcount", RET2.count(MID), "latecount", RET2.count(LATE))
print("COD2 chars", len(COD2), "SQL2 chars", len(SQL2), "FE2 chars", len(FE2))
