"""One private local learner per workspace. No raw answers or chat logs."""
from contextlib import closing
import json
import sqlite3
from migration.sources import HOME, check, digest, packed
from . import learning as lesson

DB = HOME / ".local/learning.sqlite"


def operate(args, bank):
    DB.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, body BLOB NOT NULL)")
        db.execute("BEGIN IMMEDIATE")
        sessions = [json.loads(row) for row, in db.execute("SELECT body FROM sessions ORDER BY rowid")]
        action = args.action
        if action == "export":
            target = args.file.resolve()
            check(not target.is_relative_to(HOME) or target.parent == DB.parent.resolve(),
                  "学习备份请放在 .local 目录或工作区以外")
            check(target != DB.resolve(), "不能覆盖个人学习库")
            data = packed(dict(schema=1, sessions=sessions, sha256=digest(packed(sessions))))
            with args.file.open("xb") as f:
                f.write(data)
            return dict(exported=len(sessions))
        if action == "restore":
            check(not sessions, "恢复需要空的学习库，请先导出已有记录")
            backup = json.loads(args.file.read_bytes())
            items = backup["sessions"]
            check(backup["schema"] == 1 and digest(packed(items)) == backup["sha256"], "学习备份摘要不符")
            lesson.progress(bank, items)
            for s in items:
                check(isinstance(s["queue"], list) and isinstance(s["turn"], int), "会话格式错误")
                db.execute("INSERT INTO sessions VALUES (?,?)", (s["id"], packed(s)))
            return dict(restored=len(items))
        if action == "clear":
            if not args.confirm:
                return dict(scope="此工作区全部个人学习记录", sessions=len(sessions),
                            confirm="再次执行 learn clear --confirm 清除，不影响知识库")
            db.execute("DELETE FROM sessions")
            return dict(cleared=len(sessions))
        if action == "status":
            events = [e for s in sessions for e in s["events"]]
            return dict(goals=lesson.progress(bank, sessions),
                        activity=dict(sessions=len(sessions), unfinished=sum(bool(s["queue"]) for s in sessions),
                                      hints=sum(e["outcome"] == "hint" for e in events),
                                      retries=sum(e["outcome"] == "retry" for e in events),
                                      independent=sum(e["outcome"] == "independent" for e in events),
                                      assisted=sum(e["outcome"] == "assisted" for e in events)),
                        sessions=[dict(id=s["id"], turn=s["turn"], remaining=len(s["queue"])) for s in sessions])
        feedback = None
        if action in ("start", "review"):
            state = lesson.start(bank, sessions, args.lesson, args.minutes, action == "review", args.topic)
            sessions.append(state)
        else:
            matches = [s for s in sessions if s["id"] == args.session] if args.session else [
                s for s in sessions if s["queue"]]
            check(len(matches) == 1, "请先 learn status 查看并用 --session 指定唯一会话")
            state = matches[0]
            if action != "resume":
                check(args.turn is not None and args.turn == state["turn"], "请携带当前 --turn，重复或过期操作未计入")
                feedback = lesson.step(bank, state, action, args.value)
        result = lesson.view(bank, state, feedback)
        if action != "resume":
            db.execute("INSERT INTO sessions VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                       (state["id"], packed(state)))
        result["progress"] = lesson.progress(bank, sessions)
        return result
