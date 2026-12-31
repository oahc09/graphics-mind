"""Query-time evidence ranking. Runs inside the disposable GKD process only."""
import re


def _terms(text):
    return set(re.findall(r"[a-z0-9]{3,}", text.lower())) - {
        "and", "for", "how", "what", "why", "with", "does", "the", "too"}


def install(intent=None):
    from gkd import assist, diagnosis, resolver
    from gkd.registry import knowledge_units, load_json, load_list

    lexical = resolver.search
    rules = load_json("skills/graphics-knowledge/routing.yaml")["intents"]

    def search(query, domain=None, course=None, level=None, limit=10):
        text = query.lower()
        route = intent or next((k for k in assist.ORDER if any(
            assist.matches(text, word) for word in rules[k]["keywords"])), "concept")
        if route not in ("debug", "compose") or domain or course or level:
            return lexical(query, domain, course, level, limit)
        units = knowledge_units()
        hits = {h["id"]: h for h in lexical(query, limit=len(units))}
        terms = _terms(text)
        links = []
        if route == "debug":
            # A symptom may appear in the unit's question but not its title.
            for key, hit in hits.items():
                overlap = terms.intersection(_terms(units[key]["question"]))
                if len(overlap) >= 2:
                    hit["score"] += 4 * len(overlap)
                    hit["matched"].append("question:" + ",".join(sorted(overlap)))
            for rule in diagnosis.diagnose(query, top_k=1)["diagnoses"]:
                links.append((rule["rule_id"], rule["causes"][0]["gku"]))
        else:
            for pattern in load_list("composition"):
                name = pattern["name"]
                words = _terms(name)
                if (words and words <= terms) or any(token in text for token in re.findall(r"[一-鿿]{2,}", name)):
                    links.append((pattern["id"], pattern["gkus"]))
        # Reserve one slot for a direct link, retaining lexical evidence.
        for source, keys in links[:1]:
            key = next((k for k in keys if k in units), None)
            if key:
                hit = hits.get(key) or lexical(key, limit=1)[0]
                hit["score"] = max((h["score"] for h in hits.values()), default=0) + 1
                hit["matched"].append("link:" + source)
                hits[key] = hit
        return sorted(hits.values(), key=lambda h: (-h["score"], h["id"]))[:limit]

    resolver.search = search
