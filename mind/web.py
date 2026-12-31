"""Loopback-only knowledge portal with opt-in AI and read-only local retrieval."""
from argparse import Namespace
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
import threading
import subprocess
from urllib.parse import parse_qs, urlsplit

from migration.sources import HOME, check, digest, packed
from . import evidence, index, web_ai

STATIC = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}
STATIC.update({"/"+name: (name, mime) for name, mime in (
    ("study.js", "text/javascript"), ("portal.css", "text/css"), ("portal.js", "text/javascript"), ("assistant.js", "text/javascript"))})
READ = {"get": ("knowledge", "get"), "search": ("knowledge", "search"),
        "trace": ("graph", "trace"), "compare": ("algorithm", "compare"),
        "lab": ("lab", "get"), "diagnose": ("diagnose", None)}


def server(port, roots, run):
    check(0 <= port <= 65535, "端口范围错误")
    with closing(index.snapshot()) as db:
        index.check_datasets(db)
        m = index.meta(db, "manifest")
        courses = [dict(id=k, title=json.loads(data)["title"]) for k, data in db.execute(
            "SELECT id,data FROM docs WHERE source='gkd' AND json_extract(row,'$.kind')='course' ORDER BY id")]
    active = {}
    lock = threading.Lock()
    labs = {r["record_id"]: r for r in m["items"] if r["kind"] == "lab"}

    scenes = evidence.web_assets()

    class Handler(BaseHTTPRequestHandler):
        def respond(self, body, mime="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime + ("" if mime.startswith("image/") else "; charset=utf-8"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def chat(self, body):
            check(isinstance(body, dict), "请求格式错误")
            ident = web_ai.field(body, "id", 64)
            if self.path == "/api/stop":
                with lock:
                    if ident in active:
                        active[ident].set()
                return self.respond(b"{}")
            check(body.get("version") == m["version"], "请刷新页面")
            provider = web_ai.field(body, "provider", 10)
            check(provider in web_ai.PROVIDERS, "未知模型入口")
            prompt, refs, fingerprint = web_ai.prepare(body, m)
            if self.path == "/api/preview":
                return self.respond(packed(dict(references=refs, fingerprint=fingerprint, prompt=prompt)))
            check(body.get("fingerprint") == fingerprint, "待发送内容变化，请重新预览")
            check(ident and web_ai.executable(provider), "无法启动本机 CLI")
            with lock:
                check(len(active) < 2 and ident not in active, "已有进行中的请求，请稍后重试")
                active[ident] = stop = threading.Event()

            def send(**fields):
                self.wfile.write(packed(fields) + b"\n")
                self.wfile.flush()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                send(started=True)
                try:
                    with closing(web_ai.generate(provider, prompt, stop)) as stream:
                        for text in stream:
                            send(text=text)
                    send(done=True)
                except ValueError as exc:
                    send(error=str(exc))
                except (OSError, subprocess.SubprocessError, TypeError, KeyError):
                    send(error="CLI 调用失败，请检查版本和访问权限")
            except OSError:
                stop.set()
            finally:
                with lock:
                    active.pop(ident, None)

        def do_POST(self):
            # Keep prompts and answers out of URLs and request logs.
            if self.path not in ("/api/learn", "/api/preview", "/api/chat", "/api/stop"):
                return self.respond(b"{}", status=404)
            host = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host:
                return self.respond(b"{}", status=403)
            try:
                from .learning import TOPICS, catalog, transient
                size = int(self.headers.get("Content-Length", 0))
                check(0 < size <= 80000 and self.headers.get_content_type() == "application/json", "请求格式错误")
                body = json.loads(self.rfile.read(size))
                if self.path != "/api/learn":
                    return self.chat(body)
                check(isinstance(body, dict) and all(isinstance(v, str) for v in body.values()), "参数无效")
                check(body["version"] == m["version"], "请刷新页面")
                with closing(index.snapshot()) as db:
                    check(index.meta(db, "manifest")["version"] == m["version"], "索引已变化，请重启控制台")
                topic = body.get("topic") or None
                check(not topic or topic in TOPICS, "未知专题")
                result = transient(catalog(), body["action"], body.get("cursor", ""), body.get("value", ""),
                                   topic=topic, alternate=body.get("alternate") == "1")
                self.respond(packed(result))
            except ValueError as exc:
                self.respond(packed(dict(error=str(exc))), status=400)
            except (OSError, sqlite3.Error, KeyError, TypeError, IndexError, AttributeError, RecursionError):
                self.respond(packed(dict(error="请重新开始练习并检查本地快照")), status=400)

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.respond(b"{}", status=403)
            try:
                url = urlsplit(self.path)
                if url.path == "/favicon.ico":
                    return self.respond(b"", status=204)
                if url.path in scenes:
                    return self.respond(scenes[url.path], "image/webp" if url.path.endswith(".webp") else "image/png")
                if url.path in STATIC:
                    name, mime = STATIC[url.path]
                    return self.respond((HOME / "web" / name).read_bytes(), mime)
                if url.path == "/api/catalog":
                    return self.respond(packed(dict(version=m["version"], topics=m["mapping"], courses=courses, ai=web_ai.availability(),
                        reviews=m.get("reviews", {}), unresolved=m["unresolved"], counts=m["counts"],
                        labs={key: item["title"] for key, item in labs.items()})))
                action = url.path.removeprefix("/api/")
                if not url.path.startswith("/api/") or action not in (*READ, "image", "deck", "study"):
                    return self.respond(b"{}", status=404)
                query = parse_qs(url.query, max_num_fields=4)
                q = query.get("q", [""])[0].strip()
                if action in ("deck", "study"):
                    from . import study
                    with closing(index.snapshot()) as db:
                        check(study.checked(db) == m, "索引已变化，请重启工作台")
                        if action == "deck":
                            return self.respond(packed(study.deck(db, m)))
                        check(0 < len(q) <= 180, "请指定资料 ID")
                        return self.respond(packed(study.card(db, m, q)))
                check(0 < len(q) <= 180, "请提供 1 至 180 个字符")
                if action == "image":
                    lab = labs[q]
                    asset = next((a for a in lab["artifacts"] if a["sha256"] == query["hash"][0]
                                  and a["path"].lower().endswith(".png")), None)
                    check(asset, "未找到实验图片")
                    base = roots[lab["source"]].resolve()
                    path = (base / asset["path"]).resolve()
                    check(path.is_relative_to(base), "实验路径越界")
                    raw = path.read_bytes()
                    check(digest(raw) == asset["sha256"], "实验图片已变化")
                    return self.respond(raw, "image/png")
                cmd, op = READ[action]
                terms = q.split() if action == "compare" else [q]
                check(len(terms) <= 6, "一次最多比较六个主题")
                result = run(Namespace(cmd=cmd, action=op, gif_root=roots["gif"], gkd_root=roots["gkd"],
                                       snapshot=True, queries=terms, symptom=[q], params=[q]))
                if action == "get" and result.get("primary", {}).get("origin", {}).get("kind") == "course":
                    from .library import course_view
                    with closing(index.snapshot()) as db:
                        course = course_view(db, result["primary"]["origin"]["record_id"], "status")
                    result["lessons"] = course["lectures"] + course["homeworks"]
                check(result["version"] == m["version"], "索引版本已变化，请重启控制台")
                self.respond(packed(result))
            except (KeyError, OSError, sqlite3.Error):
                self.respond(packed(dict(error="数据或文件不可用，请核对来源")), status=404)
            except ValueError as exc:
                self.respond(packed(dict(error=str(exc))), status=400)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(port, roots, run):
    with server(port, roots, run) as http:
        print(f"Graphics Mind  http://127.0.0.1:{http.server_port}/", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
    return dict(status="stopped")
