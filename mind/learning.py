"""Short, evidence-bound lessons. Stateless turns never contribute to saved progress."""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
import json
import re
import uuid

from migration.sources import check, digest, packed
from . import index, domains

TOPICS = ("PCF", "PCSS", "VSM", "GGX", "IBL", "TAA")
ACTIONS = ("answer", "hint", "show", "skip")
COURSE = "GAMES202"
LESSONS = ("GAMES202-RTR-01", "GAMES202-RTR-02", "GAMES202-HW1")


def pin_lessons(bank):
    for g in bank.values():
        pin = g.pop("review")
        g["pin"] = pin if pin == digest(packed(g)) else None


def catalog(demo=False):
    if demo:
        bank = {key: body for key, group, body in index.lesson_rows(index.LESSONS.read_bytes())
                if group == "shadows"}
        pin_lessons(bank)
        from .demo import experiment
        check(experiment()["radius_texels"]["PCSS"] == 3, "示例依据变化")
        bank.pop("control")
        for g in bank.values():
            g.update(sources=["DEMO-01"], observation="一维教学示例，不计入课程进度")
        return bank
    with closing(index.snapshot()) as db:
        index.check_lessons(db)
        bank = {key: json.loads(body) for key, body in db.execute("SELECT id, body FROM lessons ORDER BY rowid")}
        pin_lessons(bank)
        m = index.meta(db, "manifest")
        if domains.ACTIVE.exists():
            check(domains.saved() == domains.anchor(m), "当前快照不一致，请先核对活动版本")
        for lesson in LESSONS:
            index.record(db, lesson, "gkd")
        for g in bank.values():
            ids = m["mapping"][g["topic"]]
            lab = g["lab"]
            check(g["sources"] == [ids["gif"], ids["gkd"], lab] and lab in ids["labs"], "引用不匹配")
            docs = [index.record(db, ids[s], s) for s in ("gif", "gkd")]
            review = m.get("reviews", {}).get(ids["domain"], {})
            check(review.get("status") not in ("revoked", "rejected"), "专题内容已隔离")
            row = db.execute("SELECT results FROM labs WHERE id=?", (lab,)).fetchone()
            check(row, "缺少实验记录")
            result = json.loads(row[0])
            actual = digest(packed([d["data"] for d in docs] + [result]))
            if (actual != g["basis"] or review.get("status") != "promoted" or
                    any(d["origin"].get("review_status") != "promoted" for d in docs)):
                g["pin"] = None
                continue
            if g["topic"] not in TOPICS[:2]:
                g["observation"] = f"延伸观察 · {lab}，" + {
                    "GGX": "固定视角，对比不同粗糙度的能量记录。",
                    "VSM": "比较可见率均值，均值无法定位漏光位置。",
                    "TAA": "同时对比闪烁和平均误差，检查历史裁剪的影响。",
                    "IBL": "对比 split_sum 与参考值，注意入射条件。"
                }[g["topic"]]
                continue
            metrics = result["metrics"]
            g["observation"] = ("历史 CPU 对照 · LAB-05 的 PCF 半径从 1 到 2，边缘宽度从 "
                                f'{metrics["edge_widths"]["pcf_r1"]} 到 {metrics["edge_widths"]["pcf_r2"]}。'
                                if lab == "LAB-05" else
                                "历史 CPU 对照 · LAB-004 改变光源大小。部分可见像素数不能代替设备计时。")
    return bank


def progress(bank, sessions):
    result = {}
    today = date.today()
    chronological = sorted(((event.get("time", event["day"]), s["id"], event)
                            for s in sessions for event in s["events"]), key=lambda item: item[0])
    for goal, g in bank.items():
        status, due, last = "new", None, None
        first = None
        for _, session_id, e in chronological:
            if e["goal"] != goal:
                continue
            if e["pin"] != g["pin"]:
                if status == "new":
                    status = "stale"
                continue
            last = e["variant"]
            if e["outcome"] == "independent":
                if first and session_id != first[0] and last != first[1]:
                    status = "verified"
                    due = date.fromisoformat(e["day"]) + timedelta(days=7)
                else:
                    status, due = "passed", None
                first = (session_id, last)
            elif e["outcome"] == "skip":
                if status in ("new", "stale"):
                    status = "viewed"
            else:
                status, due, first = "practice", None, None
        result[goal] = dict(status=status if g["pin"] else "stale", last=last,
                            due=str(due) if due else None, ready=not due or due <= today)
    return result


def start(bank, history, lesson=LESSONS[1], minutes=10, review=False, topic=None):
    check(lesson in LESSONS and 1 <= minutes <= 60, "讲次或时间无效")
    status = progress(bank, history)
    goals = list(bank)
    if topic in TOPICS[2:]:
        goals = [k for k in bank if bank[k]["topic"] == topic]
        lesson = "TOPIC-" + topic
    elif topic == "PCF" or lesson == LESSONS[0]:
        goals = ["visibility"]
    elif lesson == LESSONS[2]:
        goals = ["control"]
    elif not review or topic:
        goals = ["visibility", "radius", "control"]
    goals = [k for k in goals if k in bank]
    if review:
        goals = [k for k in goals if status[k]["last"] is not None and status[k]["ready"]]
        goals.sort(key=lambda k: status[k]["status"] != "practice")
    goals = [k for k in goals if k in bank and bank[k]["pin"]]
    check(goals, "无可用练习，可能尚未到期、没有学习记录或题目待复核")
    queue = [dict(goal=k, variant=int(status[k]["last"] == 0), pin=bank[k]["pin"])
             for k in goals[:max(1, minutes // 3)]]
    return dict(id=uuid.uuid4().hex, lesson=lesson, queue=queue, hints=0, mistakes=0,
                events=[], turn=0)


def current(bank, state):
    check(state["queue"], "本轮已完成")
    item = state["queue"][0]
    g = bank[item["goal"]]
    check(g["pin"] and item["pin"] == g["pin"], "依据变更，暂停此题，请重新开始")
    check(item["variant"] in (0, 1), "题号无效")
    return g, g["questions"][item["variant"]]


def correct(value, answer):
    value = value.strip().upper()
    if isinstance(answer, str):
        check(value in ("A", "B", "C"), "请选择 A、B 或 C")
        return value == answer
    check(re.fullmatch(r"(?:\d{1,8}(?:\.\d{1,8})?|\.\d{1,8}|\d{1,8}/[1-9]\d{0,7})%?", value),
          "请输入数字、分数或百分数，例如 1/2")
    return Fraction(value.rstrip("%")) / (100 if value.endswith("%") else 1) == Fraction(str(answer))


def step(bank, state, action, value=""):
    check(action in ACTIONS, "未知操作")
    g, q = current(bank, state)
    item = state["queue"][0]
    outcome = action
    feedback = ""
    advance = False
    if action == "hint" and state["hints"] < 2:
        state["hints"] += 1
        feedback = q["hints"][state["hints"]-1]
    elif action == "skip":
        advance = True
        feedback = "已跳过，不计独立完成。"
    elif action in ("show", "hint"):
        outcome, advance = "show", True
    elif correct(value, q["answer"]):
        outcome = "assisted" if state["hints"] or state["mistakes"] else "independent"
        advance = True
        feedback = "有辅助完成。" if outcome == "assisted" else "独立答对。"
    else:
        outcome = "retry"
        state["mistakes"] += 1
        state["hints"] = max(state["hints"], min(2, state["mistakes"]))
        feedback = "再想一步。" + q["hints"][state["hints"]-1]
    if advance:
        state["queue"].pop(0)
        if outcome != "skip":
            feedback += q["solution"]
            if item["goal"] != "control":
                feedback += " " + g["observation"]
        if outcome in ("show", "assisted") and not item.get("extra"):
            state["queue"].insert(0, dict(item, variant=1-item["variant"], extra=True))
        state.update(hints=0, mistakes=0)
    state["turn"] += 1
    event = dict(item, day=date.today().isoformat(), time=datetime.now(timezone.utc).isoformat(), outcome=outcome, turn=state["turn"])
    state["events"].append(event)
    return dict(outcome=outcome, message=feedback, sources=g["sources"])


def view(bank, state, feedback=None):
    out = dict(session=state["id"], turn=state["turn"], lesson=state["lesson"],
               remaining=len(state["queue"]), feedback=feedback, done=not state["queue"])
    if state["queue"]:
        g, q = current(bank, state)
        out.update(goal=state["queue"][0]["goal"], title=g["title"], prompt=q["prompt"],
                   choice=isinstance(q["answer"], str), hints=q["hints"][:state["hints"]], sources=g["sources"])
    else:
        out.update(summary=[(e["goal"], e["outcome"]) for e in state["events"]],
                   next="回到关联资料，固定其他条件，预测改变一个参数的影响。下次换一道题复核。")
    return out


def transient(bank, action, token="", value="", **options):
    """An untrusted cursor for Web/Skill. No access to the progress store."""
    feedback = None
    if action == "start":
        alternate = options.pop("alternate", False)
        state = start(bank, [], **options)
        if alternate:
            for item in state["queue"]:
                item["variant"] = 1
    else:
        from base64 import urlsafe_b64decode
        check(0 < len(token) <= 4096, "需要上一步的 --cursor")
        try:
            state = json.loads(urlsafe_b64decode(token))
        except RecursionError as exc:
            raise ValueError("游标无效") from exc
        check(isinstance(state, dict) and isinstance(state.get("events"), list), "游标无效")
        check(type(state["queue"]) is list and 0 < len(state["queue"]) <= len(bank)
              and state["hints"] in (0, 1, 2) and isinstance(state["mistakes"], int), "游标无效")
        check(all(isinstance(item, dict) and isinstance(item.get("goal"), str)
                  and item["goal"] in bank and type(item.get("variant")) is int
                  for item in state["queue"]) and type(state["turn"]) is int
              and all(isinstance(e, dict) and isinstance(e.get("goal"), str)
                      and isinstance(e.get("outcome"), str) for e in state["events"]), "游标无效")
        feedback = step(bank, state, action, value)
    out = view(bank, state, feedback)
    from base64 import urlsafe_b64encode
    # Carry only completed outcomes, never user text or personal progress.
    state["events"] = [dict(goal=e["goal"], outcome=e["outcome"]) for e in state["events"]
                       if e["outcome"] not in ("retry", "hint")]
    out["cursor"] = urlsafe_b64encode(packed(state)).decode() if state["queue"] else ""
    return out


def parser(cmds):
    from pathlib import Path
    cmd = cmds.add_parser("learn", help="图形学专题陪练与资料自测")
    cmd.add_argument("action", choices=["read", "start", *ACTIONS, "resume", "status", "review", "export", "restore", "clear"])
    cmd.add_argument("--json", action="store_true")
    cmd.add_argument("--save", action="store_true")
    cmd.add_argument("--course", choices=[COURSE], default=COURSE)
    cmd.add_argument("--lesson", choices=LESSONS)
    cmd.add_argument("--topic", choices=TOPICS)
    cmd.add_argument("--record", help="资料自测，如 gkd:GAMES202-RTR-02 或 LAB-004")
    cmd.add_argument("--mode", choices=["study", "debug"], default="study")
    cmd.add_argument("--minutes", type=int, default=10)
    cmd.add_argument("--session")
    cmd.add_argument("--turn", type=int)
    cmd.add_argument("--value", default="")
    cmd.add_argument("--cursor", default="")
    cmd.add_argument("--file", type=Path)
    cmd.add_argument("--confirm", action="store_true")


def run(args, offline):
    import sys
    action = args.action
    if action == "read":
        from .study import read
        check(args.record and not args.demo and not args.save, "请在完整快照指定 --record，资料自测不计分")
        return read(args.record)
    check(not args.record, "--record 仅用于 learn read")
    if args.topic in TOPICS[2:]:
        check(not args.lesson and args.mode == "study" and not args.demo, "独立专题请勿指定讲次、示例或 debug")
    args.lesson = args.lesson or (LESSONS[2] if args.mode == "debug" else LESSONS[1])
    check(not (args.topic == "PCF" and args.lesson == LESSONS[2]), "HW1 练习使用 PCSS 对照")
    check(not args.save or action == "start", "--save 仅用于开始学习")
    check(not args.demo or not args.save, "示例练习不保存进度")
    check(action not in ("export", "restore") or args.file, "请指定 --file")
    check(not args.cursor or (action in ACTIONS and not args.session and not args.save), "游标仅用于临时练习")
    saved = args.save or (action != "start" and not args.cursor)
    check(not saved or not (offline or args.demo), "示例和只读 Skill 不保存进度，请用 --cursor")
    check(not args.demo or args.lesson != LESSONS[2], "示例不提供作业练习")
    scope = "local" if saved else "demo" if args.demo else "temporary"

    def invoke():
        if action in ("clear", "export"):
            bank = {}
        else:
            bank = catalog(args.demo)
        if saved:
            from .learning_store import operate
            return operate(args, bank)
        return transient(bank, action, args.cursor, args.value, lesson=args.lesson,
                         minutes=args.minutes, topic=args.topic)

    result = invoke()
    if not args.json and sys.stdin.isatty() and action in ("start", "resume", "review"):
        print(result["lesson"], "自动保存" if saved else "本次临时练习")
        while not result["done"]:
            print(result["title"], result["prompt"], *result["sources"])
            if result["hints"]:
                print(result["hints"][-1])
            try:
                line = input("作答 / 提示 / 答案 / 跳过 / 暂停 > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line in ("暂停", "退出", "不记录"):
                break
            action = args.action = {"提示": "hint", "答案": "show", "跳过": "skip"}.get(line, "answer")
            args.value = line
            args.session, args.turn = result["session"], result["turn"]
            args.cursor = result.get("cursor", "")
            try:
                result = invoke()
                print(result["feedback"]["message"])
            except ValueError as exc:
                print(exc)
    return dict(result, scope=scope)
