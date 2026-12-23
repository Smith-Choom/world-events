"""python3 -m world_events [--open]"""
import argparse
import os
import pathlib
import sys
import webbrowser

from . import pipeline

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEYS = ("CLOUDFLARE_API_TOKEN", "CONGRESS_API_KEY")


def read_env():
    """Keys from the environment, else from .env. Values are never printed."""
    env = {}
    try:
        for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() in KEYS:
                env[name.strip()] = value.strip().strip("\"'")
    except OSError:
        pass
    for name in KEYS:
        if os.environ.get(name, "").strip():
            env[name] = os.environ[name].strip()
    return env


def main(argv=None):
    parser = argparse.ArgumentParser(prog="world_events", description="Build the World Events page.")
    parser.add_argument("--out", default=str(ROOT / "out"), help="folder for the page")
    parser.add_argument("--state", default=str(ROOT / ".state" / "state.json"), help="cached memory file")
    parser.add_argument("--state-url", default=os.environ.get("WORLD_EVENTS_STATE_URL") or None,
                        help="published state.json to read back")
    parser.add_argument("--gdelt-files", type=int, help="read this many 15-minute news files (catching up by hand)")
    parser.add_argument("--open", action="store_true", help="open the page when done")
    args = parser.parse_args(argv)
    data = pipeline.run(args.out, args.state, args.state_url, env=read_env(), gdelt_files=args.gdelt_files)
    page = os.path.join(args.out, "index.html")
    print("wrote %s" % page)
    if args.open:
        webbrowser.open(pathlib.Path(page).resolve().as_uri())
    # A failed source is shown on the page; it does not fail the run.
    return 0 if data else 1


if __name__ == "__main__":
    sys.exit(main())
