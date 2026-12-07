"""Render an Analysis as compact text (for the agent) and JSON (for programs)."""

from __future__ import annotations

from dataclasses import asdict

from .analysis import Analysis
from .labels import rate_label, t

HEAD = {
    "en": ("voice analysis", "baseline", "profile", "this clip (relative only)",
           "transcript", "overall", "vs baseline", "pitch", "rate", "syl/s",
           "expressiveness", "peaks", "pauses", "none",
           {"monotone": "monotone", "normal": "normal", "lively": "lively", "unknown": "?"},
           "word", "segment"),
    "tr": ("ses analizi", "referans", "kayıtlı profil", "bu kayıt (sadece göreli)",
           "metin", "genel", "referansa göre", "perde", "hız", "hece/sn",
           "ifade", "zirveler", "duraklamalar", "yok",
           {"monotone": "dümdüz", "normal": "normal", "lively": "canlı", "unknown": "?"},
           "kelime", "bölüm"),
}


def _signed(x: float | None, unit: str) -> str:
    return "—" if x is None else f"{x:+.1f}{unit}"


EMOTION_HEAD = {
    "tr": ("duygu ipuçları", "ses modeli emotion2vec+; kategori Türkçede sık yanılır, "
           "kelimeler ve enerjiyle birlikte yorumla", "enerji",
           {"high": "yüksek", "normal": "normal", "low": "düşük"}),
    "en": ("emotion hints", "voice model emotion2vec+; categories are often wrong, "
           "interpret with the words and energy", "energy",
           {"high": "high", "normal": "normal", "low": "low"}),
}


def _emotion_lines(a: Analysis, lang: str) -> list[str]:
    from .emotion import LABELS_TR

    if not a.phrases:
        return []
    head, caveat, energy_word, energy_names = EMOTION_HEAD.get(lang, EMOTION_HEAD["en"])
    name = (lambda k: LABELS_TR.get(k, k)) if lang == "tr" else (lambda k: k)
    lines = [f"{head} ({caveat}):"]
    for p in a.phrases:
        text = p.text if len(p.text) <= 38 else p.text[:35] + "…"
        model = ", ".join(f"{name(k)} {v:.2f}" for k, v in list(p.scores.items())[:2])
        acoustic = f"{_signed(p.delta_db, ' dB')}, {_signed(p.pitch_st, ' st')}"
        lines.append(f"  {p.start:5.1f}-{p.end:5.1f}s  {text:<38}  model: {model:<24} "
                     f"{energy_word}: {energy_names[p.energy]} ({acoustic})")
    return lines


def to_dict(a: Analysis) -> dict:
    d = asdict(a)
    d.pop("curves", None)
    for pd, p in zip(d.get("phrases", []), a.phrases):
        pd["energy"] = p.energy
    d["overall"] = {
        "delta_db": round(a.overall_delta_db, 1),
        "pitch_st": a.overall_pitch_st,
        "expressiveness": a.expressiveness,
        "rate": rate_label(a.rate_ratio),
    }
    return d


def to_text(a: Analysis, lang: str = "tr", max_rows: int = 60) -> str:
    h = HEAD.get(lang, HEAD["en"])
    b = a.baseline
    src = h[2] if b.source == "profile" else h[3]
    pitch_ref = f", {b.pitch_hz:.0f} Hz" if b.pitch_hz else ""
    lines = [f"[{h[0]} · {a.duration_s:.1f} s · {h[1]}: {src} ({b.level_db:.1f} dBFS{pitch_ref})]"]
    r = a.baseline_rejected
    if r:
        if lang == "tr":
            lines.append(f"not: kayıtlı profil kullanılmadı: bu kaydın perdesi {r['clip_pitch_hz']:.0f} Hz, "
                         f"profil {r['pitch_hz']:.0f} Hz ({r['diff_st']:+.1f} st). Büyük ihtimalle başka "
                         "bir konuşmacı; değerler bu kaydın kendi ortalamasına göre.")
        else:
            lines.append(f"note: saved profile ignored: this clip's pitch is {r['clip_pitch_hz']:.0f} Hz, "
                         f"the profile's {r['pitch_hz']:.0f} Hz ({r['diff_st']:+.1f} st). Probably a "
                         "different speaker; values are relative to this clip.")
    if a.transcript:
        lines.append(f'{h[4]}: "{a.transcript}"')

    unit_name = h[15] if a.unit_kind == "word" else h[16]
    lines.append(f"{unit_name:<14} {'zaman' if lang == 'tr' else 'time':>11}  "
                 f"{'Δ dB':>6}  {'Δ st':>6}  {'şekil' if lang == 'tr' else 'shape':<9} label")
    for u in a.units[:max_rows]:
        tags = [t(u.loudness, lang)]
        if u.pitch != "normal":
            tags.append(t(u.pitch, lang))
        lines.append(
            f"{u.text[:14]:<14} {u.start:5.2f}-{u.end:5.2f}  {u.delta_db:+6.1f}  "
            f"{_signed(u.pitch_st, ''):>6}  {t(u.shape, lang):<9} {', '.join(tags)}"
        )
    if len(a.units) > max_rows:
        lines.append(f"… (+{len(a.units) - max_rows})")

    expr = h[14][a.expressiveness]
    pitch_sd = f" (σ {a.pitch_std_st:.1f} st)" if a.pitch_std_st is not None else ""
    rate = (f"{a.rate_sps:.1f} {h[9]}" + (f" ×{a.rate_ratio:.2f} {t(rate_label(a.rate_ratio), lang)}"
            if a.rate_ratio else "")) if a.rate_sps else "—"
    lufs = f" · {a.lufs:.1f} LUFS" if a.lufs is not None else ""
    lines.append(
        f"{h[5]}: {_signed(a.overall_delta_db, ' dB')} {h[6]}{lufs} · {h[7]} "
        f"{_signed(a.overall_pitch_st, ' st')} · {h[8]} {rate} · {h[10]}: {expr}{pitch_sd}"
    )

    peaks = sorted((u for u in a.units if u.loudness in ("loud", "shout", "emphasis")),
                   key=lambda u: -u.delta_db)[:3]
    if peaks:
        lines.append(f"{h[11]}: " + ", ".join(
            f'"{u.text}" {u.start:.2f}s {u.delta_db:+.1f} dB ({t(u.loudness, lang)})' for u in peaks))
    pauses = ", ".join(f"{s:.2f}-{e:.2f}s" for s, e in a.pauses) or h[13]
    lines.append(f"{h[12]}: {pauses}")
    lines.extend(_emotion_lines(a, lang))
    return "\n".join(lines)
