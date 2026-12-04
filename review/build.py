"""Copy the review page and its cards (results/identity_review.json) into a folder to publish (argv[1])."""
import shutil, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
shutil.copy(root / "review/identity_review.html", out / "index.html")
shutil.copy(root / "results/identity_review.json", out / "cards.json")
