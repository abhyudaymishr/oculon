#!/usr/bin/env python3
"""
Oculon Static Web Portal Builder & Cross-Browser Engine
------------------------------------------------------
Builds the static GitHub Pages deployment payload for Account B (tesseractthou-code/tessracting-oculon).
Supports all modern browsers:
- Google Chrome (Desktop, Android, iOS)
- Microsoft Edge (Windows, Mac, iOS, Android, High-Contrast mode)
- Brave Browser (Brave Shields, aggressive ad-blocking, local font fallback)
- Safari / WebKit (macOS, iOS)
- Firefox / Gecko
"""

import os
import shutil
from pathlib import Path
from typing import Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT_DIR / "dist_pages"

WEB_DIR = ROOT_DIR / "src" / "oculon" / "web"

PAGES_REPO_README = """# 👁️ Oculon Web Maps (GitHub Pages Portal)

Live static web map mirror for **OCULON: Predictive Crime Hotspot Mapping Assistant**.
Optimized for **Google Chrome**, **Microsoft Edge**, **Brave Browser**, **Apple Safari**, and **Mozilla Firefox**.

- **Live Website**: [https://tesseractthou-code.github.io/tessracting-oculon/](https://tesseractthou-code.github.io/tessracting-oculon/)
- **Upstream Source Code**: [https://github.com/abhyudaymishr/oculon](https://github.com/abhyudaymishr/oculon)
- **Live Hugging Face Space & MCP Server**: [https://abhyudaymishr-oculon.hf.space](https://abhyudaymishr-oculon.hf.space)

---

## 🗺️ Available Maps

| Map View | File Route |
| :--- | :--- |
| **All-in-One Hotspot Explorer** | [`/maps/four_dataset_hotspot_explorer.html`](./maps/four_dataset_hotspot_explorer.html) |
| **Missing Persons Spatiotemporal Map** | [`/maps/missing_persons_map.html`](./maps/missing_persons_map.html) |
| **Stolen Vehicles Hotspot Map** | [`/maps/stolen_vehicles_map.html`](./maps/stolen_vehicles_map.html) |
| **Bodies & Mobiles Timeline Map** | [`/maps/mobiles_and_bodies_map.html`](./maps/mobiles_and_bodies_map.html) |

---

*Automatically generated and deployed via GitHub Actions CI/CD from `abhyudaymishr/oculon`.*
"""

def find_map_file(filename: str) -> Optional[Path]:
    candidate_dirs = [
        ROOT_DIR / "maps",
        ROOT_DIR / "src" / "oculon" / "maps",
        ROOT_DIR / "hf_space" / "maps",
        ROOT_DIR / "app",
        ROOT_DIR / "app" / "individual_maps",
    ]
    for d in candidate_dirs:
        candidate = d / filename
        if candidate.exists() and candidate.is_file():
            return candidate
    return None

def build():
    from sync_dashboard import sync
    sync()
    print(f"--> Building Oculon static web pages site...")
    print(f"    Root directory: {ROOT_DIR}")
    print(f"    Output dir:     {OUTPUT_DIR}")

    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    dest_maps_dir = OUTPUT_DIR / "maps"
    dest_maps_dir.mkdir(parents=True, exist_ok=True)

    # Copy all html maps
    map_files = [
        "four_dataset_hotspot_explorer.html",
        "missing_persons_map.html",
        "mobiles_and_bodies_map.html",
        "stolen_vehicles_map.html",
    ]

    for filename in map_files:
        src_file = find_map_file(filename)
        if src_file:
            shutil.copy2(src_file, dest_maps_dir / filename)
            print(f"    [+] Copied map: {filename} from {src_file.parent.name} ({src_file.stat().st_size / 1024:.1f} KB)")
        else:
            raise FileNotFoundError(f"CRITICAL: map file {filename} could not be located in any candidate directory!")

    # Write root index.html
    shutil.copy2(WEB_DIR / "index.html", OUTPUT_DIR / "index.html")
    shutil.copytree(WEB_DIR / "assets", OUTPUT_DIR / "assets")
    print("    [+] Created model collection, first-visit guide and shared dashboard assets")

    # Write .nojekyll for GitHub Pages
    (OUTPUT_DIR / ".nojekyll").write_text("", encoding="utf-8")
    print("    [+] Created .nojekyll")

    # Write README.md for pages repo
    (OUTPUT_DIR / "README.md").write_text(PAGES_REPO_README, encoding="utf-8")
    print("    [+] Created README.md")

    print("--> Build complete! Total files generated:")
    for p in OUTPUT_DIR.rglob("*"):
        if p.is_file():
            print(f"    - {p.relative_to(OUTPUT_DIR)} ({p.stat().st_size / 1024:.1f} KB)")

if __name__ == "__main__":
    build()
