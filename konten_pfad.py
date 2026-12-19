"""Ablageort der eigenen Daten."""
import os

BASIS = os.environ.get("COCKPIT_BASIS") or os.path.join(
    os.path.expanduser("~"), ".config", "claude-cockpit")
