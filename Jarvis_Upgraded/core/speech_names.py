"""User-entered spellings for local speech recognition. No audio history."""
import re


def vocabulary(value):
    """One name per line. Optional alternative spellings follow a vertical bar."""
    rows=[]
    for line in str(value or "").splitlines():
        fields=tuple(" ".join(x.split()) for x in line.split("|") if x.strip())
        if not fields:
            continue
        if len(rows)>=12 or len(fields)>5 or any(len(x)>60 or not all(
                c.isalnum() or c in " .'-’" or "\u0900"<=c<="\u097f" or "\u0c80"<=c<="\u0cff"
                for c in x) for x in fields):
            raise ValueError("Use up to 12 names, one per line, with up to four alternate spellings per name.")
        rows.append(fields)
    return tuple(rows)


def hints(rows):
    return ", ".join(row[0] for row in rows)[:280]


_PODCAST=re.compile(
    r"(?P<head>(?:(?:hey +)?jarvis[, ]+)?(?:please +)?"
    r"(?:search(?: (?:on )?(?:youtube|google|spotify))?(?: for)?|look up|google) +)"
    r"(?P<name>[\w.'’ -]{1,90}?)(?:['’]s)? +pod[ -]?casts?"
    r"(?P<tail>(?: (?:on|in) (?:youtube|google|spotify))?[.?!]?)",re.I)


def podcast(text):
    hit=_PODCAST.fullmatch(" ".join(text.split()))
    if hit and not re.search(r"\b(?:then|and|also|open|launch|send|delete|run)\b",hit["name"],re.I):
        return hit
    return None


def with_name(hit,name):
    return hit["head"]+name+" podcast"+hit["tail"]


def spelling(text,rows):
    """Only substitute exact saved spellings in the name slot of a search."""
    hit=podcast(text)
    if hit:
        name=hit["name"].casefold().strip()
        for row in rows:
            if any(name==variant.casefold() for variant in row):
                return with_name(hit,row[0])
    return text
