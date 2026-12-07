"""Caption layers from narration: Whisper word timings in, plan.json layers out.

Each caption is one short phrase (fits the caption style's 2 lines), shown from
its first word until the next caption starts, so the screen never flickers
empty mid-sentence. The word the speaker stresses most (loudest relative to
the rest of the clip, measured like voice-sense does) is highlighted, but only
when it really stands out: a highlight on every caption means nothing.
"""

from __future__ import annotations

import re

MAX_CHARS = 30        # ~2 lines of the default 76 px caption on a 1080 px canvas
MAX_DUR_S = 2.6       # longer than this and the viewer finishes reading and waits
BREAK_GAP_S = 0.35    # a pause this long starts a new caption
HOLD_GAP_S = 0.6      # shorter silences keep the previous caption on screen
TAIL_S = 0.25         # how long a caption stays after its last word otherwise
EMPHASIS_DB = 3.0     # stressed word: this much above the caption's median level
MIN_WORDS_SPLIT = 2   # never leave a single word alone because of a soft break
MAX_HIGHLIGHT_SHARE = 1 / 3   # at most every third caption gets a highlight

# A caption should not end on a word that leans on the next one ("tek bir | obje"),
# nor start with one that leans on the previous ("kalmaması | için").
WEAK_END = {"bir", "ve", "ile", "ama", "çok", "en", "daha", "bu", "şu", "o", "her", "hiç",
            "the", "a", "an", "and", "of", "to", "in", "on", "with", "for", "my", "your", "very"}
NO_START = {"için", "gibi", "kadar", "ile", "da", "de", "mi", "mı", "mu", "mü", "bile",
            "etmeyi", "etmek", "olarak", "sonra", "önce"}
# Never highlighted: they are stressed in speech but carry no meaning on screen.
NO_HIGHLIGHT = WEAK_END | NO_START | {"biraz", "şey", "yani", "artık", "gerçekten", "kesinlikle",
                                      "really", "just", "so", "this", "that", "even", "now",
                                      "then", "gotta", "also", "still", "here", "there"}

_SENTENCE_END = (".", "?", "!", "…")
_SOFT_END = (",", ";", ":")


def _clean(text: str) -> str:
    return text.strip()


def _bare(text: str) -> str:
    return re.sub(r"[^\w'’]", "", text)


def _key(text: str) -> str:
    return _bare(text).casefold()


def group(words, *, max_chars: int = MAX_CHARS, max_dur: float = MAX_DUR_S,
          break_gap: float = BREAK_GAP_S) -> list[list[int]]:
    """Indices of words per caption. Breaks at sentence ends, pauses, commas
    (if the caption already has a few words), and at the length/duration limit."""
    groups: list[list[int]] = []
    cur: list[int] = []
    for i, w in enumerate(words):
        if cur:
            prev = words[cur[-1]]
            text_len = len(" ".join(_clean(words[j].text) for j in cur + [i]))
            hard = prev.text.rstrip().endswith(_SENTENCE_END) or w.start - prev.end >= break_gap
            soft = prev.text.rstrip().endswith(_SOFT_END) and len(cur) >= MIN_WORDS_SPLIT
            full = text_len > max_chars or w.end - words[cur[0]].start > max_dur
            if full and not (hard or soft):
                if _key(w.text) in NO_START and text_len <= max_chars + 8:
                    cur.append(i)            # keep the postposition with its phrase
                    continue
                if _key(prev.text) in WEAK_END and len(cur) > 1:
                    groups.append(cur[:-1])  # move the leaning word to the next caption
                    cur = [cur[-1], i]
                    continue
            if hard or soft or full:
                groups.append(cur)
                cur = []
        cur.append(i)
    if cur:
        groups.append(cur)
    # A lone word left at the end of a sentence reads badly: join it back if it fits.
    merged: list[list[int]] = []
    for g in groups:
        if merged and len(g) == 1:
            prev = merged[-1]
            text = " ".join(_clean(words[j].text) for j in prev + g)
            ends = words[prev[-1]].text.rstrip().endswith(_SENTENCE_END)
            if not ends and len(text) <= max_chars + 6 and words[g[0]].start - words[prev[-1]].end < break_gap:
                prev.extend(g)
                continue
        merged.append(g)
    return merged


def caption_layers(words, levels_db=None, *, offset: float = 0.0, max_chars: int = MAX_CHARS,
                   max_dur: float = MAX_DUR_S, emphasis_db: float = EMPHASIS_DB,
                   until: float | None = None) -> list[dict]:
    """words: objects with .text/.start/.end (seconds in the narration file).
    levels_db: per-word level (e.g. Analysis.units[i].delta_db) or None.
    offset: where the narration starts on the plan's timeline.
    until: timeline end; the last caption never runs past it."""
    if levels_db is not None and len(levels_db) != len(words):
        levels_db = None
    keep = [i for i, w in enumerate(words) if _bare(w.text)]
    words = [words[i] for i in keep]
    if levels_db is not None:
        levels_db = [levels_db[i] for i in keep]
    groups = group(words, max_chars=max_chars, max_dur=max_dur)
    layers = []
    stress: list[tuple[float, int, str]] = []   # (how much it stands out, layer index, word)
    for k, g in enumerate(groups):
        start = words[g[0]].start
        end = words[g[-1]].end
        nxt = words[groups[k + 1][0]].start if k + 1 < len(groups) else None
        to = nxt if nxt is not None and nxt - end < HOLD_GAP_S else end + TAIL_S
        if nxt is not None:
            to = min(to, nxt)
        text = " ".join(_clean(words[j].text) for j in g).rstrip(",;:")
        layer = {"type": "caption", "text": text,
                 "from": round(start + offset, 2), "to": round(to + offset, 2), "auto": True,
                 # spoken time of every word: drives word-by-word and karaoke animations
                 "words": [[round(words[j].start + offset, 2), round(words[j].end + offset, 2)]
                           for j in g]}
        if until is not None:
            layer["to"] = min(layer["to"], round(until, 2))
        if layer["to"] - layer["from"] < 0.2:
            continue
        if levels_db is not None and len(g) >= 2:
            cand = [j for j in g if _key(words[j].text) not in NO_HIGHLIGHT
                    and len(_bare(words[j].text)) >= 3]
            if cand:
                top = max(cand, key=lambda j: levels_db[j])
                rest = sorted(levels_db[j] for j in g if j != top)
                lift = levels_db[top] - rest[len(rest) // 2]
                if lift >= emphasis_db:
                    stress.append((lift, len(layers), _bare(words[top].text)))
        layers.append(layer)
    # Highlight only the strongest few, so a highlight still means something.
    limit = max(1, round(len(layers) * MAX_HIGHLIGHT_SHARE))
    for _, idx, word in sorted(stress, reverse=True)[:limit]:
        layers[idx]["highlight"] = [word]
    return layers


def merge_into_plan(plan: dict, layers: list[dict]) -> tuple[dict, int]:
    """Replace earlier auto captions (\"auto\": true) with new ones. Hand-made
    captions stay; auto captions that overlap them in time are dropped."""
    kept = [l for l in plan.get("layers", []) if not l.get("auto")]
    manual = [(l.get("from", 0), l.get("to", 0)) for l in kept if l.get("type") in ("caption", "pill")]
    new = [l for l in layers
           if not any(l["from"] < b and a < l["to"] for a, b in manual)]
    plan["layers"] = kept + new
    return plan, len(layers) - len(new)
