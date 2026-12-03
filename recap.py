#!/usr/bin/env python3
"""Claude Code Recap: a "Wrapped" for your year with Claude Code.

Reads your local Claude Code data (CLI, IDE extensions and the desktop app Code tab:
~/.claude/projects/**/*.jsonl), computes aggregate stats and generates a static
page docs/index.html, ready to publish as-is on GitHub Pages.

No dependencies, no network calls. The text of your prompts is never written to the
output (only aggregate counters).
"""
import argparse
import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

STOP = set("""
alors aussi avec avoir bien cette comme dans donc elle elles encore entre était être faire fait
mais même moins nous pour plus puis sans sont sous tout tous très vous votre leur leurs
ainsi après avant cela celui celle ceux chez dont ici ils juste peut peux veux voudrais voudrait
quel quelle quels quoi que qui quand quel comment pourquoi sur une des les aux par pas son ses
the and for are but not you your with this that have from they will would there their what about
which when make like just into than then them some could should also been were more other
please merci thanks thank peux-tu pourrais est-ce qu'il qu'on c'est j'ai n'est d'un d'une l'utilisateur
fichier code claude system reminder tool file
""".split())

POLITE = re.compile(r"\b(merci|thanks|thank you|thx|please|s'il te pla[iî]t|s'il vous pla[iî]t|stp|svp)\b", re.I)
BUGS = re.compile(r"\b(bug|erreur|error|crash|plante|marche pas|fonctionne pas|broken|fix|corrige)\b", re.I)
FILLERS = {
    "thanks": r"\b(merci(?: beaucoup)?|thanks(?: a lot)?|thank you(?: so much)?|thx|cheers)\b",
    "please": r"\b(please|pls|s'il (?:te|vous) pla[iî]t|stp|svp)\b",
    "can you / could you": r"\b(can you|could you|would you|will you|peux[- ]tu|pourrais[- ]tu|pourriez[- ]vous|pouvez[- ]vous|est[- ]ce que (?:tu|vous) (?:peux|pouvez))\b",
    "I was wondering...": r"\b(i was wondering(?: if)?|would you mind|do you think you could|if you don'?t mind|je me demandais(?: si)?|[cç]a te d[eé]rangerait|si [cç]a ne te d[eé]range pas)\b",
    "hello / hi": r"^\s*(hello|hi|hey|salut|bonjour|coucou|bonsoir)\b",
    "sorry": r"\b(sorry|my bad|d[eé]sol[eé]e?|pardon)\b",
    "softeners (just, actually...)": r"\b(just|actually|basically|really|simply|perhaps|maybe|juste|en fait|du coup|genre|vraiment|peut-[eê]tre)\b",
}
FILLER_RX = {k: re.compile(v, re.I) for k, v in FILLERS.items()}
WORD = re.compile(r"[a-zA-ZÀ-ÿ'’-]{4,}")
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
TAGS = re.compile(r"<(command-[a-z-]+|local-command-[a-z-]+|ide_[a-z_]+|pasted_content[^>]*)>.*?</\1>", re.S)


def parse_ts(s):
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone()
    except Exception:
        return None


def clean_prompt(content):
    """Renvoie le texte réellement tapé par l'utilisateur (ou '')."""
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
        content = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(content, str):
        return ""
    content = REMINDER.sub("", content)
    content = TAGS.sub("", content)
    return content.strip()


def count_fillers(text, acc):
    acc.prompt_words += len(text.split())
    for label, rx in FILLER_RX.items():
        for m in rx.finditer(text):
            acc.fillers[label] += 1
            acc.filler_words += len(m.group(0).split())


class Acc:
    def __init__(self):
        self.prompt_words = 0
        self.filler_words = 0
        self.fillers = collections.Counter()
        self.events = []  # (datetime, session_key)
        self.sessions = collections.defaultdict(list)
        self.prompts = 0
        self.prompt_chars = 0
        self.longest_prompt = 0
        self.assistant_msgs = 0
        self.subagent_msgs = 0
        self.tok = collections.Counter()
        self.thinking_tokens = 0
        self.models = collections.Counter()
        self.tools = collections.Counter()
        self.projects = collections.Counter()
        self.words = collections.Counter()
        self.polite = 0
        self.bugs = 0
        self.questions = 0
        self.web = 0
        self.sources = collections.Counter()


def read_claude_code(root, acc, year, keep_words):
    files = sorted(root.rglob("*.jsonl"))
    for f in files:
        usage_by_id = {}
        try:
            fh = f.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                t = d.get("type")
                if t not in ("user", "assistant"):
                    continue
                ts = parse_ts(d.get("timestamp", ""))
                if not ts or (year and ts.year != year):
                    continue
                sid = d.get("sessionId") or f.stem
                msg = d.get("message") or {}
                cwd = d.get("cwd") or ""
                proj = Path(cwd).name if cwd else ""
                if t == "user":
                    if d.get("isMeta"):
                        continue
                    text = clean_prompt(msg.get("content"))
                    if not text:
                        continue
                    if d.get("isSidechain"):
                        continue
                    acc.prompts += 1
                    acc.prompt_chars += len(text)
                    acc.longest_prompt = max(acc.longest_prompt, len(text))
                    acc.events.append(ts)
                    acc.sessions[sid].append(ts)
                    acc.sources["claude-code"] += 1
                    if proj and not proj.startswith("scratch-"):
                        acc.projects[proj] += 1
                    elif proj:
                        acc.projects["(no folder)"] += 1
                    acc.polite += len(POLITE.findall(text)); count_fillers(text, acc)
                    acc.bugs += len(BUGS.findall(text))
                    acc.questions += text.count("?")
                    if keep_words:
                        for w in WORD.findall(text.lower()):
                            w = w.strip("'’-")
                            if len(w) >= 4 and w not in STOP and not w.startswith("http"):
                                acc.words[w] += 1
                else:
                    if d.get("isSidechain"):
                        acc.subagent_msgs += 1
                    mid = msg.get("id") or d.get("uuid")
                    u = msg.get("usage") or {}
                    prev = usage_by_id.get(mid)
                    if prev is None or (u.get("output_tokens", 0) >= prev[0].get("output_tokens", 0)):
                        usage_by_id[mid] = (u, msg.get("model"), ts)
                    for b in msg.get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            acc.tools[b.get("name", "?")] += 1
                    acc.events.append(ts)
                    acc.sessions[sid].append(ts)
        for u, model, ts in usage_by_id.values():
            acc.assistant_msgs += 1
            if model and not model.startswith("<"):
                acc.models[model] += 1
            acc.tok["input"] += u.get("input_tokens", 0) or 0
            acc.tok["output"] += u.get("output_tokens", 0) or 0
            acc.tok["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
            acc.tok["cache_write"] += u.get("cache_creation_input_tokens", 0) or 0
            acc.thinking_tokens += (u.get("output_tokens_details") or {}).get("thinking_tokens", 0) or 0
            st = u.get("server_tool_use") or {}
            acc.web += (st.get("web_search_requests", 0) or 0) + (st.get("web_fetch_requests", 0) or 0)


def active_minutes(times, gap=10):
    times = sorted(times)
    total = 0.0
    for a, b in zip(times, times[1:]):
        d = (b - a).total_seconds() / 60
        if d <= gap:
            total += d
    return total


def build_stats(acc, year, anonymize, keep_words):
    if not acc.events:
        return None
    days = collections.Counter(e.date() for e in acc.events)
    hours = [0] * 24
    weekdays = [0] * 7
    months = [0] * 12
    for e in acc.events:
        hours[e.hour] += 1
        weekdays[e.weekday()] += 1
        months[e.month - 1] += 1
    sorted_days = sorted(days)
    best_streak = cur = 1
    for a, b in zip(sorted_days, sorted_days[1:]):
        cur = cur + 1 if (b - a).days == 1 else 1
        best_streak = max(best_streak, cur)
    sess_info = []
    for sid, ts in acc.sessions.items():
        sess_info.append((active_minutes(ts), len(ts), min(ts)))
    sess_info.sort(reverse=True)
    total_min = sum(s[0] for s in sess_info)
    night = sum(hours[h] for h in (0, 1, 2, 3, 4, 5))
    early = sum(hours[h] for h in (5, 6, 7, 8))
    n = len(acc.events)
    busiest_day, busiest_day_n = days.most_common(1)[0]
    peak_hour = max(range(24), key=lambda h: hours[h])
    top_tools = acc.tools.most_common(8)
    out_tok = acc.tok["output"]

    # Persona
    edits = sum(acc.tools.get(k, 0) for k in ("Edit", "Write", "NotebookEdit"))
    reads = sum(acc.tools.get(k, 0) for k in ("Read", "Grep", "Glob"))
    shell = sum(acc.tools.get(k, 0) for k in ("Bash", "PowerShell"))
    web = acc.web + sum(v for k, v in acc.tools.items() if "Web" in k or "browser" in k.lower())
    avg_prompt = acc.prompt_chars / max(1, acc.prompts)
    filler_pct = 100 * acc.filler_words / max(1, acc.prompt_words)
    if filler_pct >= 4 and acc.filler_words >= 20:
        persona = ("The Polite Diplomat", "🎩", "You say please to a machine. Claude noticed, and honestly, it's a good look.")
    elif night / n > 0.18:
        persona = ("The Night Owl", "🦉", "Your best ideas show up when the rest of the world sleeps. Claude does too, technically, but it won't say a thing.")
    elif early / n > 0.25:
        persona = ("The Early Bird", "🌅", "Coffee, Claude, and three files already edited before everyone else opened their inbox.")
    elif edits > reads and edits > 40:
        persona = ("The Builder", "🏗️", "You don't chat, you construct. Claude holds the bricks, you hold the plan.")
    elif shell > edits and shell > 40:
        persona = ("The Terminal Chief", "⌨️", "You like it when things actually run. Your commands have more chapters than a novel.")
    elif web > 30:
        persona = ("The Explorer", "🧭", "One question leads to another, then to twenty tabs. Peak curiosity.")
    elif avg_prompt > 400:
        persona = ("The Novelist", "📜", "Your prompts are real specs. Claude never gets lost with you.")
    elif best_streak >= 7:
        persona = ("The Marathoner", "🏃", f"{best_streak} days in a row. Claude is part of your routine, like coffee.")
    else:
        persona = ("The Curious Generalist", "🎲", "A bit of everything, everywhere, all the time. Impossible to put in a box.")

    projects = []
    if not anonymize:
        projects = acc.projects.most_common(5)
    else:
        projects = [(f"Project {i + 1}", c) for i, (_, c) in enumerate(acc.projects.most_common(5))]

    return {
        "year": year,
        "range": [sorted_days[0].isoformat(), sorted_days[-1].isoformat()],
        "sources": dict(acc.sources),
        "active_days": len(days),
        "sessions": len(acc.sessions),
        "active_hours": round(total_min / 60, 1),
        "longest_session_min": round(sess_info[0][0]) if sess_info else 0,
        "longest_session_msgs": max((s[1] for s in sess_info), default=0),
        "prompts": acc.prompts,
        "assistant_messages": acc.assistant_msgs,
        "subagent_messages": acc.subagent_msgs,
        "avg_prompt_chars": round(avg_prompt),
        "longest_prompt_chars": acc.longest_prompt,
        "tokens": dict(acc.tok),
        "thinking_tokens": acc.thinking_tokens,
        "models": acc.models.most_common(6),
        "tools": top_tools,
        "tool_calls": sum(acc.tools.values()),
        "web_requests": acc.web,
        "projects": projects,
        "hours": hours,
        "weekdays": weekdays,
        "months": months,
        "peak_hour": peak_hour,
        "busiest_day": [busiest_day.isoformat(), busiest_day_n],
        "best_streak": best_streak,
        "night_share": round(100 * night / n),
        "words": acc.words.most_common(8) if keep_words else [],
        "polite": acc.polite,
        "fillers": acc.fillers.most_common(),
        "filler_total": sum(acc.fillers.values()),
        "filler_words": acc.filler_words,
        "prompt_words": acc.prompt_words,
        "filler_pct": round(filler_pct, 1),
        "filler_tokens": round(acc.filler_words * 1.4),
        "bugs": acc.bugs,
        "questions": acc.questions,
        "persona": {"name": persona[0], "emoji": persona[1], "text": persona[2]},
        "novels": round(out_tok * 0.75 / 90000, 2),
    }


COUNTERS = ("tok", "models", "tools", "projects", "words", "sources", "fillers")
SCALARS = ("prompt_words", "filler_words", "prompts", "prompt_chars", "assistant_msgs", "subagent_msgs", "thinking_tokens", "polite", "bugs", "questions", "web")


def dump_acc(acc, path, year):
    """Fichier d'agrégats d'une machine : horodatages + compteurs, aucun texte de prompt."""
    data = {"version": 1, "year": year,
            "sessions": {k: [t.isoformat() for t in v] for k, v in acc.sessions.items()},
            "longest_prompt": acc.longest_prompt}
    for k in SCALARS:
        data[k] = getattr(acc, k)
    for k in COUNTERS:
        data[k] = dict(getattr(acc, k))
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def merge_dump(acc, path, machine):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for sid, ts in data["sessions"].items():
        times = [dt.datetime.fromisoformat(t) for t in ts]
        acc.sessions[f"{machine}:{sid}"].extend(times)
        acc.events.extend(times)
    for k in SCALARS:
        setattr(acc, k, getattr(acc, k) + data.get(k, 0))
    for k in COUNTERS:
        getattr(acc, k).update(data.get(k, {}))
    acc.longest_prompt = max(acc.longest_prompt, data.get("longest_prompt", 0))


def fake_data(acc, year):
    """Données fictives pour prévisualiser la page sans toucher à tes vraies données."""
    import random
    rnd = random.Random(42)
    day = dt.datetime(year, 1, 3, tzinfo=dt.timezone.utc).astimezone()
    for d in range(0, 340):
        if rnd.random() < 0.35:
            continue
        for s in range(rnd.randint(1, 3)):
            hour = rnd.choices(range(24), [3, 2, 1, 1, 0, 0, 1, 3, 6, 8, 9, 7, 5, 6, 8, 9, 8, 6, 5, 5, 6, 6, 5, 4])[0]
            t = (day + dt.timedelta(days=d)).replace(hour=hour, minute=rnd.randint(0, 20))
            sid = f"demo-{d}-{s}"
            for k in range(rnd.randint(4, 40)):
                t += dt.timedelta(minutes=rnd.randint(0, 4), seconds=rnd.randint(0, 59))
                acc.events.append(t)
                acc.sessions[sid].append(t)
                acc.prompts += 1
                acc.prompt_chars += rnd.randint(20, 600)
                acc.assistant_msgs += 1
                acc.tok["output"] += rnd.randint(300, 3000)
                acc.tok["input"] += rnd.randint(1, 40)
                acc.tok["cache_read"] += rnd.randint(20000, 90000)
                acc.tok["cache_write"] += rnd.randint(0, 20000)
                acc.models[rnd.choices(["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"], [6, 3, 1])[0]] += 1
                acc.tools[rnd.choices(["Read", "Edit", "Bash", "Grep", "Write", "WebSearch"], [9, 7, 8, 5, 3, 2])[0]] += 1
                acc.projects[rnd.choice(["site-perso", "bot-discord", "jeu-2d", "api-boutique", "scripts"])] += 1
    acc.polite, acc.bugs, acc.questions = 37, 212, 480
    acc.prompt_words = acc.prompt_chars // 6
    acc.fillers.update({"can you / could you": 312, "please": 204, "thanks": 167, "softeners (just, actually...)": 143, "hello / hi": 58, "I was wondering...": 21, "sorry": 12})
    acc.filler_words = 1100
    acc.words.update({"button": 41, "color": 33, "why": 29, "deploy": 24, "error": 22, "version": 19, "image": 17, "menu": 15})
    acc.longest_prompt = 4800
    acc.thinking_tokens = 1_900_000
    acc.sources["demo"] = acc.prompts


def main():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Generate your Claude Code Recap.")
    ap.add_argument("--dump", metavar="FILE", help="Write this machine's aggregates (for multi-PC merging)")
    ap.add_argument("--merge", nargs="+", metavar="FILE", help="Merge --dump files from other machines")
    ap.add_argument("--demo", action="store_true", help="Use fake data (preview)")
    ap.add_argument("--year", type=int, default=None, help="Year to analyze (default: year of the most recent activity)")
    ap.add_argument("--claude-dir", default=str(Path.home() / ".claude" / "projects"), help="Claude Code transcripts folder")
    ap.add_argument("--anonymize", action="store_true", help="Hide project names (recommended before publishing)")
    ap.add_argument("--no-words", action="store_true", help="Hide your most-used words")
    ap.add_argument("--name", default="", help="First name or nickname shown on the page")
    ap.add_argument("--out", default=str(HERE / "docs"), help="Output folder (default: ./docs)")
    a = ap.parse_args()

    year = a.year
    if a.demo:
        year = year or dt.date.today().year
        acc = Acc()
        fake_data(acc, year)
        stats = build_stats(acc, year, a.anonymize, True)
        stats["name"] = a.name or "Demo"
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
        tpl = (HERE / "template.html").read_text(encoding="utf-8")
        (out / "index.html").write_text(tpl.replace("/*__DATA__*/null", json.dumps(stats, ensure_ascii=False).replace("</", "<\\/")), encoding="utf-8")
        print(f"Demo preview generated: {out / 'index.html'}")
        return
    if year is None:
        year = dt.date.today().year
        # si l'année en cours n'a pas de données, on prend la plus récente trouvée
        probe = Acc()
        read_claude_code(Path(a.claude_dir), probe, year, False)
        if not probe.events:
            years = set()
            for f in Path(a.claude_dir).rglob("*.jsonl"):
                for line in f.open(encoding="utf-8", errors="replace"):
                    m = re.search(r'"timestamp":"(\d{4})-', line)
                    if m:
                        years.add(int(m.group(1)))
            year = max(years) if years else year

    acc = Acc()
    keep_words = not a.no_words
    if Path(a.claude_dir).exists():
        read_claude_code(Path(a.claude_dir), acc, year, keep_words)

    if a.dump:
        dump_acc(acc, a.dump, year)
        print(f"This machine's aggregates written to {a.dump} (merge with --merge)")
    for i, m in enumerate(a.merge or []):
        merge_dump(acc, m, f"m{i}")
    stats = build_stats(acc, year, a.anonymize, keep_words)
    if not stats:
        sys.exit(f"No activity found for {year}. Try --year, or check --claude-dir.")
    stats["name"] = a.name

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    blob = json.dumps(stats, ensure_ascii=False).replace("</", "<\\/")
    (out / "index.html").write_text(tpl.replace("/*__DATA__*/null", blob), encoding="utf-8")
    print(f"Claude Code Recap {year} generated: {out / 'index.html'}")
    print(f"  {stats['prompts']} messages, {stats['sessions']} sessions, {stats['active_hours']} active hours, persona: {stats['persona']['name']}")


if __name__ == "__main__":
    main()
