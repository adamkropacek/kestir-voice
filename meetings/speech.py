"""Offline speech recognition and extractive meeting notes.

Times are seconds on the original recording. Numbered labels identify *unverified
turns*, not voice identities. Only Meet activity intervals can supply a name.
No ML dependencies are needed for imported transcripts or for notes().
"""

from __future__ import annotations

import math
import os
import re
import signal
import threading
import time
import unicodedata
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import nullcontext
from functools import lru_cache
from itertools import chain
from pathlib import Path

_RATE = 16_000
_GAP_SECONDS = 1.5
_GAP_TEXT = "[Řeč k doposlechu]"
LANGUAGES = ("cs", "en", "sk", "de")
_DETECTION = {"auto": ("cs", "en"), "multi": LANGUAGES}
LANGS = (*LANGUAGES, *_DETECTION)


@lru_cache(maxsize=1)
def _load_model(name):
    from faster_whisper import WhisperModel
    from faster_whisper.utils import download_model

    # An incomplete local directory otherwise makes Whisper fetch a tokenizer
    # from the network even when local_files_only=True is passed to the model.
    folder = Path(name).expanduser()
    if folder.is_absolute() and not folder.is_dir():
        raise FileNotFoundError("Adresář místního modelu MEET_MODEL nebyl nalezen.")
    if not folder.is_dir():
        folder = Path(download_model(name, local_files_only=True))
    if not (folder / "tokenizer.json").is_file():
        raise RuntimeError("V místním modelu MEET_MODEL chybí tokenizer.json.")
    return WhisperModel(str(folder), device="cpu", compute_type="int8", local_files_only=True)


def _frames(path):
    """Decode incrementally, preserving timestamp discontinuities in recorded media."""
    import av

    resampler = av.audio.resampler.AudioResampler(format="fltp", layout="mono", rate=_RATE)
    # A local file handle avoids treating input paths as FFmpeg URLs.
    with (
        (nullcontext(path) if hasattr(path, "read") else Path(path).open("rb")) as source,
        av.open(source, mode="r", options={"protocol_whitelist": "pipe"}) as media,
    ):
        if not media.streams.audio:
            raise ValueError("V nahrávce chybí zvuková stopa.")
        origin = (media.start_time or 0) / av.time_base
        for packet in chain(media.decode(audio=0), [None]):  # flush final samples
            for frame in resampler.resample(packet):
                if frame is not None and frame.samples:
                    start = None if frame.time is None else round((frame.time - origin) * _RATE)
                    yield start, frame.to_ndarray()[0]


def _speech_spans(path):
    try:
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps
    except ImportError as exc:
        raise RuntimeError("Přepis vyžaduje místní knihovny Whisper a NumPy.") from exc

    parts = []
    base = size = 0

    def flush(final):
        nonlocal base, size, parts
        audio = np.concatenate(parts)
        # Keep the trailing second for VAD lookahead. If a sentence straddles
        # the boundary, reprocess it whole next time, including its initial pad.
        cut = size if final else size - _RATE
        spans = get_speech_timestamps(
            audio,
            sampling_rate=_RATE,
            min_speech_duration_ms=180,
            min_silence_duration_ms=700,
            speech_pad_ms=200,
            max_speech_duration_s=25,
        )
        for span in spans:
            left, right = span["start"], span["end"]
            if right > cut:
                cut = min(cut, left)
                break
            yield (base + left) / _RATE, (base + right) / _RATE, audio[left:right]
        parts = [audio[cut:].copy()] if size > cut else []
        base += cut
        size -= cut

    for start, data in _frames(path):
        if start is not None and abs(start - (base + size)) > _RATE // 10:
            if start < base + size:
                raise ValueError("Čas zvukové stopy se vrací zpět.")
            gap = start - base - size
            if gap < _RATE * 0.7:
                # A dropped tab packet is shorter than VAD's sentence break.
                # Preserve the source clock without cutting a word into two
                # unrelated language detections. Never alter the archived media.
                parts.append(np.zeros(gap, dtype="float32"))
                size += gap
            else:
                if parts:
                    yield from flush(True)
                base = start
        parts.append(data)
        size += len(data)
        if size >= 60 * _RATE:
            yield from flush(False)
    if not parts:
        raise ValueError("Nahrávka neobsahuje zvukové vzorky.")
    yield from flush(True)


class _Speakers:
    """Sweep Meet events once. Duplicates for one participant count as one voice."""

    def __init__(self, speakers):
        changes = defaultdict(Counter)
        for event in speakers or ():
            try:
                start, end = float(event["start"]), float(event["end"])
                name = event["speaker"]
            except (TypeError, KeyError, ValueError, OverflowError):
                continue
            if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
                continue
            if not isinstance(name, str) or not name.strip():
                continue
            changes[start][name.strip()] += 1
            changes[end][name.strip()] -= 1
        self.times = sorted(changes)
        self.active = []
        active = Counter()
        for stamp in self.times:
            active += changes[stamp]
            # None = no evidence, "" = conflicting evidence.
            self.active.append(next(iter(active)) if len(active) == 1 else ("" if active else None))

    def name(self, start, end):
        """Require one unopposed participant covering at least 80% of the interval."""
        i = max(0, bisect_right(self.times, start) - 1)
        owner, covered = None, 0.0
        while i + 1 < len(self.times) and self.times[i] < end:
            who = self.active[i]
            if who is not None:
                if not who or (owner and who != owner):
                    return None
                owner = who
                covered += min(self.times[i + 1], end) - max(self.times[i], start)
            i += 1
        return owner if covered >= (end - start) * 0.8 else None


def _recognize(model, audio, language):
    # Detect each span independently. Only the original bilingual mode treats
    # Slovak detections as commonly misclassified Czech.
    if language in _DETECTION:
        allowed = _DETECTION[language]
        detected, confidence, scores = model.detect_language(audio=audio)
        if language == "auto" and detected == "sk":
            detected = "cs"
        if detected in allowed:
            language = detected
        else:
            probabilities = Counter(dict(scores))
            if language == "auto":
                probabilities["cs"] += probabilities["sk"]
            language = max(allowed, key=probabilities.__getitem__)
            confidence = probabilities[language]
        label = language if confidence >= 0.35 else "und"
    else:
        label = language
    segments, _ = model.transcribe(
        audio,
        task="transcribe",
        language=language,
        beam_size=3,
        max_new_tokens=min(360, max(32, 16 + math.ceil(12 * len(audio) / _RATE))),
        no_repeat_ngram_size=5,
        condition_on_previous_text=False,
        word_timestamps=True,
        temperature=0.0,
        hallucination_silence_threshold=_GAP_SECONDS,
    )
    return segments, label


class SpanTimeout(Exception):
    pass


def _bounded(model, audio, language, seconds=75):
    """Bound a lazy decoder in the worker, including repeated internal seeks."""
    deadline = time.monotonic() + seconds

    def expire(*_):
        raise SpanTimeout()

    # The systemd worker owns its main thread. In threaded test harnesses use
    # a cooperative deadline instead of changing another thread's signal handler.
    alarm = (
        threading.current_thread() is threading.main_thread()
        and hasattr(signal, "setitimer")
        and not signal.getitimer(signal.ITIMER_REAL)[0]
    )
    if alarm:
        old = signal.signal(signal.SIGALRM, expire)
        signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        stream, label = _recognize(model, audio, language)
        segments = []
        for segment in stream:
            if time.monotonic() > deadline or len(segments) > 100:
                raise SpanTimeout()
            segments.append(segment)
        return segments, label
    finally:
        if alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old)


def _parts(segment, offset, limit, speakers):
    """Split on word-aligned speaker changes and holes without losing punctuation."""
    if len(segment.text.split()) > max(5, 9 * (segment.end - segment.start)):
        return
    if not segment.text.strip() or segment.compression_ratio > 2.4 or segment.avg_logprob < -1.2:
        return

    def bounds(item):
        if not (math.isfinite(item.start) and math.isfinite(item.end)):
            return None
        start = max(offset, offset + item.start)
        end = min(limit, offset + item.end)
        return (start, end) if end > start else None

    times = bounds(segment)
    if not times:
        return
    words = segment.words or []
    timed = [(bounds(w), w.word) for w in words]
    if (
        not timed
        or any(t is None for t, _ in timed)
        or "".join(w for _, w in timed).strip() != segment.text.strip()
    ):
        yield times[0], times[1], speakers.name(*times), segment.text.strip()
        return
    part = None
    for (start, end), text in timed:
        name = speakers.name(start, end)
        # A long VAD span can hold several decisions. Keep each complete
        # sentence on its own timestamp even when one person speaks throughout.
        if part and (
            name != part[2]
            or start - part[1] >= _GAP_SECONDS
            or (start - part[0] >= 1.4 and part[3].rstrip().endswith((".", "?", "!")))
            or (start - part[0] >= 3.5 and part[3].rstrip().endswith(","))
        ):
            yield part
            part = None
        if part:
            part = part[0], max(end, part[1]), name, part[3] + text
        else:
            part = start, end, name, text
    yield part


def transcribe(path, language="auto", speakers=None) -> list[dict]:
    """Decode a local recording. Silence returns [], unreadable audio/model errors raise.

    A gap marks a span where VAD detected speech but no reliable text was decoded.
    Exceptions during lazy decoding propagate so partial results cannot look complete.
    """
    return _transcribe_spans(
        _speech_spans(path), language, speakers, lambda: _load_model(os.environ.get("MEET_MODEL") or "small")
    )


def _transcribe_spans(spans, language, speakers, load_model) -> list[dict]:
    """Route speech spans from either local decoder through the same speaker and gap handling."""
    if language not in LANGS:
        raise ValueError("Jazyk přepisu musí být auto, multi, cs, en, sk nebo de.")
    from .voices import Groups

    groups = Groups()
    track = _Speakers(speakers)
    result = []
    unknown = 0
    last_unknown_end = -math.inf

    def append(start, end, name=None, text=_GAP_TEXT, lang="und", gap=True):
        nonlocal unknown, last_unknown_end
        if not name:
            if start - last_unknown_end > 0.8:
                unknown += 1
            last_unknown_end = end
            name = f"Mluvčí {unknown}"
        else:
            last_unknown_end = -math.inf
        row = dict(start=start, end=end, speaker=name, text=text.strip(), lang=lang)
        if gap:
            row["gap"] = True
        result.append(row)

    model = None
    for offset, limit, audio in spans:
        if model is None:
            model = load_model()
            required = _DETECTION.get(language, (language,))
            if not all(code in model.supported_languages for code in required):
                raise ValueError("Místní model nepodporuje všechny zvolené jazyky přepisu.")
        if limit - offset < 0.65:
            append(offset, limit)
            continue
        try:
            segments, lang = _bounded(model, audio, language)
        except SpanTimeout:
            append(offset, limit)
            continue
        cursor = offset
        first = len(result)
        for segment in segments:
            for start, end, name, text in _parts(segment, offset, limit, track):
                if not text.strip() or end <= cursor:
                    continue
                if start - cursor >= _GAP_SECONDS:
                    append(cursor, start)
                append(max(cursor, start), end, name, text, lang, gap=False)
                cursor = end
        if cursor == offset or limit - cursor >= _GAP_SECONDS:
            append(cursor, limit)
        # Prefer verified participant events. Group the remaining turns only if
        # there are no external speaker hints to conflict with the grouping.
        if not speakers and groups.model:
            for row in result[first:]:
                if row.get("gap"):
                    continue
                try:
                    left = max(0, round((row["start"] - offset) * _RATE))
                    right = round((row["end"] - offset) * _RATE)
                    group = groups.identify(audio[left:right])
                    if group:
                        row.update(speaker=f"Hlas {group}", estimated=True)
                except Exception as exc:
                    import logging

                    logging.warning("Speaker grouping disabled: %s", type(exc).__name__)
                    groups.model = None
                    break
    return result


# Patterns are deliberately conservative. Questions and tentative ideas should
# not silently become promises. Extract only original segment indices.
_DECISION = re.compile(
    r"\b(?:(?:rozhodli|dohodli|domluvili|shodli|odsouhlasili|schvalili|vybrali) jsme|"
    r"jsme (?:se )?(?:rozhodli|dohodli|domluvili|shodli|odsouhlasili|schvalili|domluveni)|"
    r"rozhodla? jsem se|schvaluj(?:i|eme)|potvrzujeme|plati tedy|plati,? ze|"
    r"dohodnuto|domluveno|schvaleno|(?:je|bylo) rozhodnuto|je schvalen[ay]|"
    r"(?:rozhodli|dohodli|zhodli|schvalili|odsuhlasili|vybrali) sme|"
    r"sme (?:sa )?(?:rozhodli|dohodli|zhodli|schvalili|odsuhlasili)|"
    r"rozhodol som sa|rozhodla som sa|schvalujeme|je rozhodnute|je schvalene|"
    r"wir haben (?:uns )?(?:entschieden|geeinigt|beschlossen|vereinbart|zugestimmt)|"
    r"wir sind uns einig|es (?:ist|wurde) (?:entschieden|beschlossen|vereinbart)|"
    r"we(?:'ve| have)? (?:decided|agreed|approved|settled on|chose)|"
    r"it(?:'s| is) (?:agreed|decided|approved)|the decision is|we approve)\b"
    r"|^(?:rozhodnuti|rozhodnutie|entscheidung|beschluss|decision|agreed)\s*[:,-]"
)
_TASK = re.compile(
    r"\b(?:(?:posl|zasl|odesl|napis|podepis)(?:u|eme|e|ou)|"
    r"(?:priprav|over|zarid|zajist|dokonc|prover|zaplat|dopln|nastav|"
    r"oprav|vytvor|vystav|potvrd|zjist|vyres)(?:im|ime|i)|"
    r"domluv(?:im|ime|i)(?!\s+se\b)|"
    r"(?:dod|pred|zavol|udel|pozad)(?:am|ame|a|aji)|"
    r"(?:zpracuj|zkontroluj|aktualizuj|naplanuj|zarezervuj)(?:i|u|eme|e)|"
    r"(?:posl|zasl|odosl|napis|podpis)(?:em|eme)|(?:priprav|vybav|zist|vyries)(?:im|ime)|"
    r"vezmem si na starost|dam(?:e)? vediet|"
    r"ich (?:schicke|sende|prufe|bestatige|erstelle|kontaktiere|ubernehme|vereinbare)|"
    r"wir (?:schicken|senden|prufen|bestatigen|erstellen|kontaktieren|ubernehmen|vereinbaren)|"
    r"(?:ich werde|wir werden)\b[^.!?]{0,80}\b(?:schicken|senden|prufen|bestatigen|"
    r"erstellen|kontaktieren|ubernehmen|vereinbaren|anrufen|vorbereiten)|"
    r"vezmu si na starost|mam za ukol|ma za ukol|dam(?:e)? vedet|"
    r"(?:'ll|will|(?:am|are|is) going to|agreed to|promised to) (?:also |then )?"
    r"(?:send|share|deliver|prepare|review|book|call|check|confirm|schedule|"
    r"provide|follow up|update|draft|finish|submit|arrange|contact|upload|fix|create|run|"
    r"get back|take care|bring|discuss|pay|write|handle|look into|set up|complete|"
    r"do|make|sign|test|forward|verify|organize|organise|email|order|report|add))\b"
    r"|^(?:ukol|uloha|aufgabe|action item|todo)\s*[:,-]"
)
_TENTATIVE = re.compile(
    r"\b(?:mozna|pokud|kdyby|asi|zda|jestli|nejsem si jist[ay]?|nevim|"
    r"zvazujeme|navrhuji|navrhuju|mohli bychom|neni (?:jeste )?(?:schvaleno|dohodnuto|domluveno)|"
    r"nebylo (?:dosud |jeste )?(?:schvaleno|dohodnuto|domluveno)|"
    r"mozno|ak|keby|neviem|nie som si ist[ay]|navrhujem|mohli by sme|"
    r"vielleicht|wenn|falls|nicht|kein(?:e|em|en|er|es)?|eventuell|vermutlich|"
    r"konnten|wurde ich|ich wurde|wir wurden|ich glaube|ich denke|"
    r"maybe|perhaps|if|might|could|would|we should|i think|we think|whether|"
    r"not sure|not yet|suppose|what about|don't think|do not think|"
    r"(?:never|not|haven't|hasn't|hadn't) (?:actually |yet )?(?:agreed|promised)|"
    r"didn't say|did not say|are we sure|i wonder)\b"
)
_GREETING = re.compile(
    r"(?:welcome to our meeting|welcome everyone|dobry den|ahoj|zdravim|dekuji|dekujeme|diky|dakujem|dakujeme|dobry den prajem|"
    r"guten tag|guten morgen|hallo|danke|vielen dank|hello|hi|thanks|thank you)"
    r"(?: everyone| vsem| vsetkym| zusammen| for your time| za vas cas| rad vas (?:zase )?vidim)?"
)
_TOKEN = re.compile(r"\w+")
_STOP = frozenset(
    "tady jsme jste kdyz tedy taky takze ktere ktera toho bude jsou bych jako "
    "toto sme ste ktore ktora ked bude ako takze sehr diese dann auch oder sich haben sind wird "
    "then will this that they with have from your about were into there would".split()
)


def _fold(text):
    text = unicodedata.normalize("NFKD", text.casefold().replace("’", "'"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def notes(segments) -> dict[str, list[int]]:
    """Return chronological, zero-based links to source segments across the whole call."""
    decisions, tasks, candidates = [], [], []
    seen, frequencies = set(), Counter()
    for i, segment in enumerate(segments):
        if segment.get("gap") or not segment.get("text"):
            continue
        text = _fold(segment["text"])
        clauses = [s for s in re.split(r"(?<=[.!?])\s+", text) if "?" not in s and not _TENTATIVE.search(s)]
        decision = any(_DECISION.search(s) for s in clauses)
        # "Dnes se domluvíme na ceně" introduces an agenda, not an assignment.
        task = any(_TASK.search(re.sub(r"\bse domluv(?:im|ime|i)\b", "", s)) for s in clauses)
        if decision:
            decisions.append(i)
        if task:
            tasks.append(i)
        tokens = _TOKEN.findall(text)
        key = " ".join(tokens)
        number = any(c.isdigit() for c in text)
        if key in seen or _GREETING.fullmatch(key):
            continue
        if not (decision or task or len(tokens) >= 4 or (number and len(tokens) >= 2)):
            continue
        seen.add(key)
        terms = {w for w in tokens if len(w) >= 4 and w not in _STOP}
        frequencies.update(terms)
        candidates.append((i, terms, 10 * decision + 9 * task + 2 * number))

    def rank(candidate):
        _, terms, bonus = candidate
        centrality = sum(min(4, frequencies[t]) for t in terms) / math.sqrt(max(1, len(terms)))
        return bonus + min(6, centrality)

    # Select a representative quote in each chronological part, including the end.
    n = len(candidates)
    count = min(n, 6)
    summary = [max(candidates[k * n // count : (k + 1) * n // count], key=rank)[0] for k in range(count)]
    return {"summary": summary, "decisions": decisions, "tasks": tasks}
