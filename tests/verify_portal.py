"""Check the packaged portal in isolation, without calling a model."""
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json
from pathlib import Path
import subprocess
import tempfile

from verify_delivery import ARCHIVE, PYTHON, parity, run, unpack


def exercise(home):
    baseline = run(home, "workspace", "init")
    with subprocess.Popen([*PYTHON, "-m", "mind", "web", "--port", "0"], cwd=home,
                          stdout=subprocess.PIPE, encoding="utf8") as service:
        try:
            url = service.stdout.readline().strip().split()[-1]
            assert url.startswith("http://127.0.0.1:")
            for asset in ("", "portal.css", "portal.js", "assistant.js", "studio.webp",
                          "topics.webp", "pcf.png", "pcss.png"):
                with urlopen(url + asset, timeout=10) as response:
                    assert response.read(), asset
            with urlopen(url + "api/catalog", timeout=10) as response:
                catalog = json.load(response)
            assert catalog["ai"]["skill"] and catalog["courses"]
            body = dict(version=catalog["version"], provider="codex", mode="ask",
                        id="preview-test", question="PCSS")
            headers = {"Origin": url.rstrip("/"), "Content-Type": "application/json"}

            def post(action, expected):
                request = Request(url + "api/" + action, json.dumps(body).encode(), headers)
                try:
                    with urlopen(request, timeout=10) as response:
                        assert response.status == expected
                        return json.load(response)
                except HTTPError as exc:
                    assert exc.code == expected, exc.code
                    return json.load(exc)

            preview = post("preview", 200)
            assert "A14-PCSS" in preview["prompt"] and preview["references"]
            body.update(fingerprint=preview["fingerprint"], question="TAA")
            assert "重新预览" in post("chat", 400)["error"]
            headers["Origin"] = "https://example.invalid"
            post("preview", 403)
            print("portal assets, courses, preview, stale confirmation and origin OK", flush=True)
        finally:
            service.terminate()
    parity(home, baseline)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("请在未启用 -O 的环境中执行验收")
    with tempfile.TemporaryDirectory() as tmp:
        exercise(unpack(ARCHIVE, Path(tmp) / "workspace"))
