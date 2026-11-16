#!/usr/bin/env python3
"""Keep packaged/HF dashboard assets and exported direct-map onboarding in sync."""
from pathlib import Path
import re
import shutil

from build_model_catalogue import ROOT, WEB, build_catalogue


def sync():
    build_catalogue()
    source_app = ROOT / "src/oculon/app.py"
    for destination in [ROOT / "hf_space/app.py", ROOT / "hf_space/src/oculon/app.py"]:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_app, destination)
    for package in ["services", "ui"]:
        shutil.copytree(ROOT / "src/oculon" / package, ROOT / "hf_space/src/oculon" / package,
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for destination in [ROOT / "hf_space/src/oculon/web", ROOT / "app"]:
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copy2(WEB / "index.html", destination / "index.html")
        shutil.copytree(WEB / "assets", destination / "assets", dirs_exist_ok=True)
    guide = (WEB / "assets/onboarding-service.js").read_text() + "\n" + (WEB / "assets/map-guide.js").read_text()
    runtime = (WEB / "assets/explorer-domain.js").read_text() + "\n" + (WEB / "assets/explorer-runtime.js").read_text()
    fragment = '<!-- oculon-map-navigator:start -->\n<script>\n' + guide + '\n</script>\n<!-- oculon-map-navigator:end -->'
    paths = list((ROOT / "src/oculon/maps").glob("*.html"))
    paths += list((ROOT / "maps").glob("*.html"))
    paths += [ROOT / "app/four_dataset_hotspot_explorer.html"]
    paths += list((ROOT / "app/individual_maps").glob("*.html"))
    for path in paths:
        if not path.exists() or "_published" in path.name:
            continue
        html = path.read_text()
        html = re.sub(r'\s*<!-- oculon-map-navigator:start -->.*?<!-- oculon-map-navigator:end -->\s*', '\n', html, flags=re.S)
        if path.name == "four_dataset_hotspot_explorer.html":
            # Retain the exact saved data payload; only replace the broken UI runtime.
            marker = html.find("/* oculon-map-runtime:start */")
            if marker < 0:
                marker = html.index("const NS=")
            end = html.index("</script>", marker)
            prefix = re.sub(r'(// Maintained map runtime[^\n]*\n)+$', '', html[:marker])
            html = prefix + "/* oculon-map-runtime:start */\n" + runtime + "\n/* oculon-map-runtime:end */\n" + html[end:]
        html = re.sub(r'\s*</body>', lambda _: '\n' + fragment + '\n</body>', html, count=1)
        path.write_text(html)
    for directory in [ROOT / "hf_space/maps", ROOT / "hf_space/src/oculon/maps"]:
        directory.mkdir(parents=True, exist_ok=True)
        for source in (ROOT / "src/oculon/maps").glob("*.html"):
            shutil.copy2(source, directory / source.name)


if __name__ == "__main__":
    sync()
    print("Dashboard and map navigator synchronized.")
