"""Fill review/identity_review.html with results/identity_review.json -> the page to publish (argv[1])."""
import json, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
cards = json.loads((root / "results/identity_review.json").read_text())
page = (root / "review/identity_review.html").read_text()
Path(sys.argv[1]).write_text(page.replace("/*DATA*/", json.dumps(cards, ensure_ascii=False).replace("<", "\\u003c")))
