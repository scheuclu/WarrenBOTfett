"""Write an episode with a language model, and refuse it until every check passes.

The model chooses the story, the scenes and the words. It never writes a number: it writes
a token, and facts.py fills it in. Code checks the rules a program can check, and a second
model compares every sentence with what the bot really did.
"""

import json
import re
import sys
from pathlib import Path
from typing import Any, Literal

from facts import FUNDS, ONES, Token, dollars, euros, percent, plain, spell
from google import genai
from pydantic import BaseModel, Field

HERE = Path(__file__).resolve().parent
# If the first model is overloaded, the next one takes over. Writer and judge never start with the same one.
WRITERS = ("gemini-4-neon", "gemini-4-carbon", "gemini-4-hydrogen")
JUDGES = ("gemini-4-hydrogen", "gemini-4-neon", "gemini-4-carbon")
DRAFTS = 6
SIGNOFF = {"scene": "signoff", "subjects": [], "title": [], "phrases": ["I'm an AI,", "and this is not investment advice."]}
WORDS = range(65, 136)  # about 30 to 60 seconds

SCENES = {
    "hook": "Always first, only once. The big portrait, with `hero` in huge type above it. Say 'bought nothing' or 'sold nothing' and a counter shows it.",
    "score": "My line racing the S&P 500's line. Say {me_total} and {index_total}, then who leads, best with {gap}. The title is drawn for you: leave it empty.",
    "share": "The big portrait fills up with the S&P 500's color to {fund_share}. Only while there is a {fund_share} token. No title.",
    "trade": "Something I bought or sold today. One subject. Its seal, with amount, share of me and price.",
    "rejected": "An order my broker rejected today. One subject. Its seal stays dashed and is crossed out.",
    "company": "One company's share price, with what I paid or with my price alarm. One subject.",
    "alarms": "Two or three companies with price alarms, listed. Two or three subjects, each with an .alarm token. Name each company in its own phrase. A second alarms line with the same subjects may say how far they must fall, with a .to_go token.",
    "account": "Everything I own as one bar: funds, companies, cash.",
    "sieve": "Many dots, of which only a few stay lit. For research that looked at `count` things and kept `kept` of them. Both must be keys of `notes`.",
    "statement": "One thought in very large type: the title, two to four rows. For a lesson or a turn in the story.",
    "days": "A calendar of the days I traded. Good before the end.",
}
Scene = Literal["hook", "score", "share", "trade", "rejected", "company", "alarms", "account", "sieve", "statement", "days"]


class Note(BaseModel):
    key: str = Field(description="short lowercase name, used in the script as {note.key}")
    number: str = Field(description="only the number, exactly as it stands in the quote, such as 12 or 5.03%")
    quote: str = Field(description="the exact words of the source that contain this number, copied letter by letter, 4 to 25 words")


class Line(BaseModel):
    scene: Scene
    subjects: list[str] = Field(description="symbols the scene shows, such as MSFT, FUND or CASHFUND, or empty")
    title: list[str] = Field(description="one or two rows of at most 17 characters. statement: two to four rows")
    phrases: list[str] = Field(description="one to four captions, spoken in order. Each ends with , . ? or !")
    count: str = Field(description="sieve only: a note key, otherwise empty")
    kept: str = Field(description="sieve only: a note key, otherwise empty")


class Draft(BaseModel):
    angle: str = Field(description="the one story this episode tells, in a sentence")
    headline: str = Field(description="YouTube title: a natural sentence in sentence case that makes someone curious, at most 60 characters, tokens allowed, no hashtags")
    summary: str = Field(description="one or two sentences for the YouTube description, tokens allowed")
    hero: str = Field(description="at most 7 characters for the hook, such as 'Day {day}' or a token that is the story")
    notes: list[Note] = Field(description="numbers from the sources that have no token, at most 3. Usually empty")
    lines: list[Line]


class Problem(BaseModel):
    phrase: str
    why: str


class Verdict(BaseModel):
    problems: list[Problem]


VOICE = """You write a short daily video for WarrenBOTfett, an AI that picks stocks on its own and tries to beat the S&P 500. The AI is the narrator and says "I".

How it sounds: dry, wry, honest about losing. Short, plain sentences that a friend with no interest in finance would follow and smile at. One idea per phrase. The joke comes from the facts, never from a pun. No hype, no exclamation marks, no "folks", no rhetorical filler, no metaphor chains.

Rules:
- Tell ONE story. Start with the most surprising true thing that happened today, not with a summary. The first event listed is usually the story.
- On a quiet day, do not report that nothing happened and stop there. Take one company I follow, or one thing I learned, that the earlier episodes have not covered: why I want it, and what stops me.
- Say the score once, at the moment it matters. It need not come second.
- Any trade or rejected order of today must be shown in its own scene.
- Never write a number, in digits or in words. Use a token in braces. "One" is allowed. A token already contains its unit and direction: write "I'm {me_total}." and never "up {me_total}". If you need a number from the sources that has no token, add a note and use {note.key}.
- Read each phrase with its tokens filled in. It must sound natural, and may have at most 60 characters. Split longer sentences at a comma into two phrases.
- Every view of a company has a date. If it was not worked on today, do not say or suggest that I looked at it today: say that I follow it, or why I do not own it.
- Only claim what the sources say. Do not invent reasons, feelings of others, or events. Explain a term instead of using jargon: no moving averages, yields, ratios or ticker symbols.
- Never repeat news or accusations about a company or person: no lawsuits, investigations, fraud, scandals or credit ratings. Talk about my decisions and prices.
- Never tell anyone to buy or sell, and never predict a price.
- Never say or suggest what kind of money or account this is, neither that it is real nor that it is not, and never name the narrator or any real person.
- Titles add something to the spoken words instead of repeating them. No full stop at the end of a one-row title.
- Between 80 and 115 spoken words in total, counted with the tokens filled in, in 5 to 8 lines. Do not write a sign-off, it is added. The last line should land the story, with a small laugh if the facts allow.
- Do not reuse the jokes, openings, structure or companies of the earlier episodes, unless something new happened to a company."""

BANNED = {
    r"\bdemo|practi[cs]e (money|account)|paper trad|real money|play money|fake money|simulat|virtual money|pretend|(actually|really|truly) (mine|my)|my own money|hard[- ]earned|in real life": "never say what kind of money or account this is",
    r"warren|bot ?fett|buffett?|berkshire|omaha|munger|oracle of": "never name the narrator or a real person",
    r"\byou should\b|\b(buy|sell) (now|it now|today if)\b|\bguarantee|\bmust[- ]buy|can'?t lose": "never give advice",
    r"lawsuit|sued\b|fraud|scandal|investigat|indict|allegation|accus|downgrade|probe\b|theft": "never repeat accusations or bad news about a company",
    r"moving average|\bDMA\b|free cash flow|\bFCF\b|\bP/E\b|\bNAV\b|\bEBITDA\b|basis point|\byield": "explain it in plain words instead",
    r"!": "no exclamation marks",
}
NUMBER_WORD = r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|percent|half|twice|double|triple|dozen)\b"


def fill(text: str, tokens: dict[str, Token]) -> tuple[str, str, list[str]]:
    """What the caption shows, what the voice says, and which tokens it holds."""
    keys = re.findall(r"\{([^{}]+)\}", text)
    show = say = text
    for k in keys:
        t = tokens[k]
        lead = lambda m, words: words[0].upper() + words[1:] if m.start() == 0 or m.string[: m.start()].rstrip()[-1:] in ".?" else words  # noqa: E731
        show = re.sub(re.escape(f"{{{k}}}"), lambda m, t=t, lead=lead: lead(m, t.show), show)
        say = re.sub(re.escape(f"{{{k}}}"), lambda m, t=t, lead=lead: lead(m, t.say), say)
    return show, say.replace("S&P", "S and P"), keys


def amount(number: str) -> float:
    return float(ONES.index(number.lower())) if number.lower() in ONES else float(re.sub(r"[^\d.]", "", number) or 0)


def note_tokens(draft: Draft) -> dict[str, Token]:
    made = {}
    for n in draft.notes:
        value = amount(n.number)
        if "%" in n.number:
            made[f"note.{n.key}"] = percent(value, n.quote)
        elif "$" in n.number or "€" in n.number:
            made[f"note.{n.key}"] = (dollars if "$" in n.number else euros)(value, n.quote)
        else:
            made[f"note.{n.key}"] = Token(spell(value) if value <= 12 else f"{value:g}", spell(value), n.quote)
    return made


def rules(draft: Draft, facts: dict[str, Any], earlier: list[dict]) -> list[str]:
    """Everything about a draft that code can judge."""
    bad: list[str] = []
    if not draft.lines or any(not line.phrases or not all(p.strip() for p in line.phrases) for line in draft.lines):
        return ["every line needs a scene and at least one phrase, and there must be 5 to 8 lines"]
    text = plain(" ".join(facts["sources"]))
    for n in draft.notes:
        if n.number.lower() not in ONES and not re.fullmatch(r"[$€]?\d[\d,]*(\.\d+)?%?", n.number):
            bad.append(f'note {n.key}: "{n.number}" is not a plain number')
        elif plain(n.quote) not in text or not re.search(rf"(?<![\d.,]){re.escape(n.number)}(?![\d]|[.,]\d)", plain(n.quote)):
            bad.append(f"note {n.key}: the quote is not word for word in the sources, or does not contain {n.number}")
    if bad:
        return bad

    tokens = facts["tokens"] | note_tokens(draft)
    every = [("headline", draft.headline), ("summary", draft.summary), ("hero", draft.hero)]
    every += [(line.scene, words) for line in draft.lines for words in [*line.title, *line.phrases]]
    for where, words in every:
        unknown = [k for k in re.findall(r"\{([^{}]+)\}", words) if k not in tokens]
        if unknown:
            bad.append(f'{where}: there is no token {{{"}, {".join(unknown)}}} in "{words}"')
            continue
        bare = re.sub(r"\{[^{}]+\}", "", words).replace("S&P 500", "")
        if re.search(r"\d", bare) or re.search(NUMBER_WORD, bare, re.I):
            bad.append(f'{where}: "{words}" contains a number that is not a token')
        for pattern, why in BANNED.items():
            if m := re.search(pattern, words, re.I):
                bad.append(f'{where}: "{m[0]}" in "{words}": {why}')
        if m := re.search(r"\b(up|down|ahead|behind|by|\$|€)\s*\{(\w+_total|\w+_today|gap|\S+\.(since|month))\}", words):
            bad.append(f'{where}: "{m[0]}": the token already says up, down, ahead or behind')
    if bad:
        return bad

    show = lambda words: fill(words, tokens)[0]  # noqa: E731
    if len(show(draft.hero)) > 7:
        bad.append(f'hero "{show(draft.hero)}" is longer than 7 characters')
    if len(show(draft.headline)) > 60:
        bad.append(f"the headline has {len(show(draft.headline))} characters, 60 is the limit")
    scenes = [line.scene for line in draft.lines]
    if not 5 <= len(scenes) <= 8:
        bad.append(f"{len(scenes)} lines, but 5 to 8 are needed")
    if scenes[0] != "hook" or scenes.count("hook") > 1:
        bad.append("the hook must be the first line, and only the first")
    if len(set(scenes)) < 4:
        bad.append("use at least 4 different scenes")
    for scene in ("score", "share", "account", "sieve", "days"):
        if scenes.count(scene) > 1:
            bad.append(f"the {scene} scene is used more than once")
    if "score" not in scenes:
        bad.append("the score scene is missing")
    for s in facts["trades"]:
        if not any(line.scene == "trade" and line.subjects == [s] for line in draft.lines):
            bad.append(f"today's trade in {s} needs its own trade scene")
    if facts["rejected"] and "rejected" not in scenes and len(facts["trades"]) < 3:
        bad.append("the rejected order needs its own scene")

    companies = facts["companies"]
    shown = [set(line["subjects"]) for old in earlier[1:][-5:] for line in old["lines"] if line["scene"] == "alarms"]
    if any(line.scene == "alarms" and set(line.subjects) in shown for line in draft.lines):
        bad.append("the same price alarms were listed in an earlier episode: tell something else")
    for line in draft.lines:
        name, s = line.scene, line.subjects
        if any(q not in companies and q not in FUNDS for q in s):
            bad.append(f"{name}: unknown subject in {s}")
            continue
        if name == "trade" and (len(s) != 1 or s[0] not in facts["trades"]) or name == "rejected" and (len(s) != 1 or s[0] not in facts["rejected"]):
            bad.append(f"{name}: {s} is not one of today's {name} symbols")
        if name == "company" and (len(s) != 1 or s[0] not in companies):
            bad.append("company: exactly one company is needed as subject")
        if name == "alarms" and (not 2 <= len(s) <= 3 or any(not companies.get(q, {}).get("alarm") for q in s)):
            bad.append(f"alarms: two or three subjects that have an alarm are needed, not {s}")
        if name == "share" and "fund_share" not in tokens:
            bad.append("share: I own no S&P 500 fund")
        if name == "sieve":
            keys = [k.removeprefix("note.").strip("{}").removeprefix("note.") for k in (line.count, line.kept)]
            size = {n.key: amount(n.number) for n in draft.notes}
            if any(k not in size for k in keys) or not (0 < size[keys[1]] < size[keys[0]] <= 60) or any(size[k] % 1 for k in keys):
                bad.append("sieve: count and kept must be two notes with whole numbers, kept smaller than count, at most 60")
        rows = [show(row) for row in line.title]
        limit = (2, 4) if name == "statement" else (0, 2) if name in ("hook", "share", "score") else (1, 2)
        if not limit[0] <= len(rows) <= limit[1]:
            bad.append(f"{name}: {len(rows)} title rows, but {limit[0]} to {limit[1]} are needed")
        bad += [f'{name}: title row "{row}" has {len(row)} characters, 17 is the limit' for row in rows if len(row) > 17]
        if not 1 <= len(line.phrases) <= 4:
            bad.append(f"{name}: {len(line.phrases)} phrases, but 1 to 4 are needed")
        for phrase in line.phrases:
            if phrase[-1:] not in tuple(",.?"):
                bad.append(f'"{phrase}" must end with a comma, full stop or question mark')
            if len(show(phrase)) > 64:
                bad.append(f'"{show(phrase)}" has {len(show(phrase))} characters, 64 is the limit: split it')
        if line.phrases and line.phrases[-1][-1:] == ",":
            bad.append(f'{name}: the last phrase "{line.phrases[-1]}" ends in the middle of a sentence')

    spoken = " ".join(fill(p, tokens)[1] for line in draft.lines for p in line.phrases)
    if len(spoken.split()) not in WORDS:
        bad.append(f"{len(spoken.split())} spoken words, but {WORDS.start} to {WORDS.stop - 1} are needed")
    simple = lambda words: re.sub(r"[^a-z{} ]", "", words.lower()).strip()  # noqa: E731
    used = {simple(p) for old in earlier for line in old["lines"] for p in line["phrases"]}
    bad += [f'"{p}" was already said in an earlier episode' for line in draft.lines if line.scene not in ("score", "alarms") for p in line.phrases if len(p.split()) > 3 and simple(p) in used]
    return bad


def brief(facts: dict[str, Any]) -> str:
    table = "\n".join(f"{{{k}}} = {t.show} ({t.about})" for k, t in facts["tokens"].items())
    events = "\n".join(f"- {e}" for e in facts["events"])
    return f"TODAY IS {facts['stage']['date']}. MY NEXT SESSION IS ON {facts['stage']['next']}.\n\nWHAT HAPPENED TODAY, most important first:\n{events}\n\nTOKENS:\n{table}\n\nSOURCES:\n" + "\n\n".join(facts["sources"])


def ask(api: genai.Client, models: tuple[str, ...], prompt: str, shape: type[BaseModel]) -> Any:
    config: Any = {
        "response_mime_type": "application/json",
        "response_schema": shape,
        "thinking_config": {"thinking_level": "medium"},
        "http_options": {"timeout": 120_000},
    }
    for model in models:
        try:
            answer = api.models.generate_content(model=model, contents=prompt, config=config)
            if answer.parsed is not None and getattr(answer.parsed, "lines", True):
                return answer.parsed
            print(f"{model}: no usable answer, trying the next model")
        except Exception as error:  # overloaded, timed out or cut off: all the same here
            print(f"{model}: {type(error).__name__} {str(error)[:120]}, trying the next model")
    raise SystemExit("No language model answered, so there is no video today.")


def judge(api: genai.Client, draft: Draft, facts: dict[str, Any]) -> list[str]:
    tokens = facts["tokens"] | note_tokens(draft)
    script = "\n".join(f"[{line.scene} {' '.join(line.subjects)}] title: {' / '.join(fill(r, tokens)[0] for r in line.title) or '-'} | spoken: {' '.join(fill(p, tokens)[0] for p in line.phrases)}" for line in draft.lines)
    prompt = f"""You check a short video before it is published without any human looking at it. The narrator is an AI that picks stocks. Compare the script with the facts, sentence by sentence.

Report a problem ONLY for one of these:
1. A claim about what happened, when, why or how much that the facts do not support or that they contradict. Check who leads, what was bought, when each company was last worked on, and words like today, yesterday, first, never, still, again, only, all.
2. Advice to buy or sell, or a prediction of a price.
3. An accusation or damaging news about a company or a person.
4. Anything that states or suggests what kind of money or account is used, or that the money is real, truly owned or not real.
5. A sentence that is broken or makes no sense once spoken aloud.

Dry humor, opinion about itself and simplification are fine. Do not report style. If all is well, return an empty list.

FACTS
{brief(facts)}

SCRIPT
headline: {fill(draft.headline, tokens)[0]}
summary: {fill(draft.summary, tokens)[0]}
hero: {fill(draft.hero, tokens)[0]}
{script}"""
    return [f'"{p.phrase}": {p.why}' for p in ask(api, JUDGES, prompt, Verdict).problems]


def finish(draft: Draft, facts: dict[str, Any]) -> dict[str, Any]:
    """The draft with its tokens filled in: this is what gets recorded, drawn and published."""
    tokens = facts["tokens"] | note_tokens(draft)
    size = {f"note.{n.key}": amount(n.number) for n in draft.notes}
    lines = []
    for line in [*(q.model_dump() for q in draft.lines), SIGNOFF]:
        phrases = [dict(zip(("show", "say", "keys"), fill(p, tokens), strict=True)) for p in line["phrases"]]
        made = {"scene": line["scene"], "subjects": line["subjects"], "title": [fill(r, tokens)[0] for r in line["title"]], "phrases": phrases}
        if line["scene"] == "hook":
            made["hero"] = fill(draft.hero, tokens)[0]
        if line["scene"] == "sieve":
            for name in ("count", "kept"):
                made[name] = int(size["note." + line[name].strip("{}").removeprefix("note.")])
            made["keptKey"] = "note." + line["kept"].strip("{}").removeprefix("note.")
        lines.append(made)
    return {
        "date": facts["date"], "angle": draft.angle, "headline": fill(draft.headline, tokens)[0], "summary": fill(draft.summary, tokens)[0],
        "draft": draft.model_dump(), "lines": lines,
    }  # fmt: skip


def write(api: genai.Client, facts: dict[str, Any], earlier: list[dict], fits: Any) -> dict[str, Any]:
    """Ask for drafts until one passes the rules, the layout and the judge."""
    example = json.loads((HERE / "example.json").read_text())
    past = "\n".join(f"{old['date']}: {json.dumps({k: old[k] for k in ('angle', 'hero', 'lines')}, ensure_ascii=False)}" for old in [example, *earlier])
    prompt = f"{VOICE}\n\nSCENES, choose what suits the story:\n" + "\n".join(f"- {k}: {v}" for k, v in SCENES.items())
    prompt += f"\n\nEARLIER EPISODES. The first one has the right tone:\n{past}\n\n{brief(facts)}"
    history = ""
    for n in range(1, DRAFTS + 1):
        draft = ask(api, WRITERS, prompt + history, Draft)
        bad = rules(draft, facts, [example, *earlier]) or fits(finish(draft, facts)) or judge(api, draft, facts)
        if not bad:
            print(f"script: draft {n} passed every check: {draft.angle}")
            return finish(draft, facts)
        print(f"script: draft {n} refused:", *bad, sep="\n  - ")
        history = f"\n\nYOUR LAST DRAFT:\n{draft.model_dump_json()}\n\nIT WAS REFUSED. Fix exactly this and keep what was good:\n- " + "\n- ".join(bad)
    sys.exit(f"No script passed the checks in {DRAFTS} drafts, so there is no video today.")
