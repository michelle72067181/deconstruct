"""Build a public demo using only the approved examples and chart renderer."""
from pathlib import Path
from shutil import copyfile
import sys

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ("index.html", "style.css", "app.js", "archive.json", "archive.pdf")

if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "verification" / "deconstruct-demo" / "dist"
    target.mkdir(parents=True, exist_ok=True)
    if {item.name for item in target.iterdir()} - (set(ASSETS) | {"charts.js"}):
        raise SystemExit("输出目录中含有其他文件，请指定一个空目录。")
    for name in ASSETS:
        copyfile(ROOT / "demo" / name, target / name)
    copyfile(ROOT / "web" / "charts.js", target / "charts.js")
    print(target)
