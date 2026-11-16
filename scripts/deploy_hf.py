#!/usr/bin/env python3
"""Overlay the validated runtime on the existing Space without rewriting its history."""
import os
from pathlib import Path
import shutil
import tempfile


def main():
    from huggingface_hub import HfApi
    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN repository secret is required to deploy AbhyudayMishr/Oculon.")
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="oculon-hf-") as temporary:
        payload = Path(temporary)
        for filename in ["app.py", "README.md", "requirements.txt", "pyproject.toml", "setup.py", "MANIFEST.in", "LICENSE"]:
            shutil.copy2(root / filename, payload / filename)
        # Code/UI only: preserve every existing hosted event table and complete store.
        for source in (root / "src/oculon").rglob("*"):
            relative = source.relative_to(root / "src/oculon")
            if not source.is_file() or "__pycache__" in relative.parts or relative.parts[0] in {"data", "maps"}:
                continue
            if source.suffix not in {".py", ".html", ".js", ".css", ".json"}:
                continue
            destination = payload / "src/oculon" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        # Maps contain only public, aggregated model layers already served to visitors.
        for source in (root / "src/oculon/maps").glob("*.html"):
            for prefix in ["maps", "src/oculon/maps"]:
                destination = payload / prefix / source.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
        # Do not upload any fitted coefficients, event tables, forecasts or complete stores.
        result = HfApi(token=token).upload_folder(repo_id="AbhyudayMishr/Oculon", repo_type="space",
            folder_path=str(payload), commit_message="Deploy verified model collection, onboarding and separated forecast services")
        print("Published validated runtime:", result.commit_url)


if __name__ == "__main__":
    main()
