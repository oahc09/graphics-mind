"""Exact identity checks plus advisory text overlap for editorial review."""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit, urlunsplit

from migration.sources import check


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def locator(value):
    value = value.strip()
    url = urlsplit(value)
    if url.hostname and url.hostname.lower() in ("doi.org", "www.doi.org", "dx.doi.org"):
        return unquote(url.path).strip("/").casefold()
    if value.startswith("10."):
        return unquote(value).rstrip("/").casefold()
    if not url.hostname:
        return value.casefold()
    return urlunsplit((url.scheme.lower(), url.netloc.lower(), url.path.rstrip("/"), url.query, ""))


def grams(text):
    text = re.sub(r"\s+", "", normalized(text))
    return {text[i:i+2] for i in range(len(text)-1)}


def warnings(title, items):
    words = grams(title)
    if len(words) < 4:
        return []
    result = []
    for key, name in items:
        other = grams(name)
        score = len(words & other) / len(words | other)
        if score >= .55:
            result.append(dict(id=key, title=name, overlap=round(score, 3)))
    return sorted(result, key=lambda row: -row["overlap"])[:5]


def claim_warnings(data, items):
    """Surface likely disagreements without adjudicating which claim is true."""
    negation = re.compile(r"\b(?:no|not|never|cannot|without)\b|不|不能|无需|禁止|无法|没有|并非")
    number = re.compile(r"\d+(?:\.\d+)?%?")

    def features(value):
        value = normalized(value)
        words = grams(number.sub("#", negation.sub("", value)))
        return words, bool(negation.search(value)), number.findall(value)

    terms, negative, values = features(data)
    if len(terms) < 5:
        return []
    conflicts = []
    for key, body in items:
        if not isinstance(body, str):
            continue
        other, polarity, numbers = features(body)
        if not other or len(other) < len(terms) / 2 or len(other) > len(terms) * 2:
            continue
        score = len(terms & other) / len(terms | other)
        if score < .6:
            continue
        if negative != polarity or (values and numbers and values != numbers):
            conflicts.append(dict(id=key, type="polarity" if negative != polarity else "quantity",
                                  overlap=round(score, 3), excerpt=body[:200]))
    return sorted(conflicts, key=lambda row: -row["overlap"])[:5]


def compare(data, key, other):
    check(normalized(data["title"]) != normalized(other["title"]), f"重复标题 {key}")
    for field in ("sha256", "run_id"):
        check(not data.get(field) or data[field] != other.get(field), f"重复内容 {key}")
    same = locator(data.get("locator", "")) == locator(other.get("locator", ""))
    if same and data["kind"] == other.get("kind"):
        if data["kind"] in ("paper", "source") and not data["locator"].startswith("SRC-"):
            raise ValueError(f"重复来源 {key}")
        check(normalized(data["summary"]) != normalized(other.get("summary", "")), f"相同来源与正文 {key}")


def check_active(db, data):
    titles = db.execute("SELECT id,title FROM search").fetchall()
    title = normalized(data["title"])
    for key, existing in titles:
        if not (data["kind"] == "source" and key == data["locator"]):
            check(title != normalized(existing), f"重复标题 {key}")
    for key, raw in db.execute("SELECT id,data FROM docs WHERE id LIKE 'REF-%' OR source='mind'"):
        if not (data["kind"] == "source" and key == data["locator"]):
            compare(data, key, json.loads(raw))
    if data["kind"] in ("paper", "source"):
        for key, raw in db.execute("SELECT id,data FROM docs WHERE json_extract(CAST(row AS TEXT),'$.kind')=?",
                                   (data["kind"],)):
            item = json.loads(raw)
            for field in ("doi", "url"):
                if isinstance(item.get(field), str):
                    check(locator(data["locator"]) != locator(item[field]), f"来源已登记 {key}")
    claims = db.execute("""SELECT id, coalesce(json_extract(CAST(data AS TEXT),'$.summary'),
                          json_extract(CAST(data AS TEXT),'$.principle')) FROM docs
                          WHERE json_extract(CAST(row AS TEXT),'$.kind') IN ('concept','gku','paper')""")
    return warnings(data["title"], titles) + claim_warnings(data["summary"], claims)
