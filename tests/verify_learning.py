"""Offline release drill for M43, without touching the developer's learning data."""
from pathlib import Path
import json
import tempfile
import zipfile

from verify_delivery import ARCHIVE, run, unpack


def verify(root):
    home = unpack(ARCHIVE, root / "workspace")
    run(home, "workspace", "init")
    skill = unpack(ARCHIVE.with_name("graphics-mind.zip"), root / "skill")
    run(skill, "doctor", skill=True)
    for action in ("start", "answer"):
        params = () if action == "start" else ("--value", "25%", "--cursor")
        cli = run(home, "learn", action, *params, *([cli["cursor"]] if params else []))
        offline = run(skill, "learn", action, *params, *([offline["cursor"]] if params else []), skill=True)
        for field in ("goal", "prompt", "feedback", "sources"):
            assert cli[field] == offline[field], field
    assert cli["goal"] == "radius" and cli["feedback"]["outcome"] == "independent"
    for args in (("start", "--topic", "TAA"), ("read", "--record", "gkd:GAMES202-Final"),
                 ("read", "--record", "LAB-004")):
        local = run(home, "learn", *args)
        offline = run(skill, "learn", *args, skill=True)
        assert local["prompt"] == offline["prompt"] and local.get("notes") == offline.get("notes")
    run(skill, "learn", "start", "--save", skill=True, fail=True)
    run(skill, "doctor", skill=True)
    assert not list(skill.rglob("learning.sqlite*")) and not list(home.rglob("learning.sqlite*"))
    print("CLI / Skill prompt, citations, scoring and read-only checks OK", flush=True)

    state = run(home, "learn", "start", "--save")
    run(home, "learn", "hint", "--turn", "0")
    run(home, "index", "rebuild")
    saved = run(home, "learn", "resume")
    assert saved["session"] == state["session"] and saved["turn"] == 1 and saved["hints"]
    run(home, "learn", "export", "--file", ".local/progress.json")
    for cmd in (("skill", "build", "--require-promoted"), ("workspace", "build")):
        release = run(home, *cmd)
        with zipfile.ZipFile(home / release["archive"]) as z:
            assert not any("learning.sqlite" in name or "progress.json" in name for name in z.namelist())
            assert not any(state["session"].encode() in z.read(name) for name in z.namelist())
    print("Rebuild / resume OK, both releases exclude personal data")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp))
