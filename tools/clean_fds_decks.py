#!/usr/bin/env python3
"""Make copies of FDS / FDS+Evac input files with the personal data left out.

Run this on YOUR computer, before uploading. Needs only Python 3.8 or newer.

    python clean_fds_decks.py  FOLDER_WITH_DECKS  OUTPUT_FOLDER
    python clean_fds_decks.py  FOLDER_WITH_DECKS  OUTPUT_FOLDER  --stairs-only

It reads *.fds files only; PDFs, e-mails, logs and everything else are never copied. From each
file it keeps the technical records (&MESH ... /) and drops every comment, because that is
where names, addresses, e-mails and home folders are written. Titles are blanked. E-mail
addresses, web addresses and home folders inside the records are replaced by "removed".

Your originals are not touched. Look at the output before you upload it: report.txt lists every
file, and repeats the free text that is left (identifiers such as 'Door_1') so you can check it.
--stairs-only copies just the files that contain stairs, corridors between floors or inclines,
which is all ClowdSafe needs for now.
"""
import argparse
import re
import sys
from pathlib import Path

START = re.compile(r"[ \t]*&([A-Za-z][A-Za-z0-9_]*)")
STAIRS = {"STRS", "CORR", "EVSS"}
PERSONAL = [
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),                                  # e-mail
    re.compile(r"(?:https?://|www\.)[^\s'\",]+", re.I),                           # web address
    re.compile(r"(?:[A-Za-z]:)?[\\/](?:Users|home)[\\/][^\s'\",]*", re.I),        # home folder
]
TITLE = re.compile(r"(\bTITLE\s*=\s*)('[^']*'|\"[^\"]*\")", re.I)
HEADER = (
    "Modified copy: comments, titles and personal data removed with ClowdSafe clean_fds_decks.py.\n"
    "The licence of the original file still applies (FDS+Evac guide decks: GPL-3.0-only).\n\n"
)


def records(text):
    """Yield (group, record text) for every namelist record, without comments."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = START.match(lines[i])
        if not m:
            i += 1  # text outside a record is a comment
            continue
        out, quote, done, first = [], None, False, i
        while i < len(lines) and not done:
            if i > first and quote is None and START.match(lines[i]):
                raise ValueError(f"line {first + 1}: &{m[1]} is never closed with /")
            kept = []
            for ch in lines[i]:
                if quote:
                    quote = None if ch == quote else quote
                elif ch in "'\"":
                    quote = ch
                elif ch == "!":
                    break  # comment to the end of the line
                elif ch == "/":
                    kept.append(ch)
                    done = True
                    break
                kept.append(ch)
            out.append("".join(kept).rstrip())
            i += 1
        if not done:
            raise ValueError(f"line {first + 1}: &{m[1]} is never closed with /")
        yield m[1].upper(), "\n".join(x for x in out if x.strip())


def clean(text):
    """Return (cleaned text, set of groups, number of personal items replaced)."""
    kept, groups, hits = [], set(), 0
    for group, rec in records(text):
        groups.add(group)
        rec = TITLE.sub(lambda m: m[1] + "'removed'", rec)
        for pattern in PERSONAL:
            rec, n = pattern.subn("removed", rec)
            hits += n
        kept.append(rec)
    return HEADER + "\n".join(kept) + "\n", groups, hits


def main():
    ap = argparse.ArgumentParser(description="Copy FDS input files without personal data.")
    ap.add_argument("source", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--stairs-only", action="store_true")
    a = ap.parse_args()
    if not a.source.is_dir():
        sys.exit(f"Not a folder: {a.source}")
    if a.output.exists() and any(a.output.iterdir()):
        sys.exit(f"The output folder is not empty, choose a new one: {a.output}")
    src, dst = a.source.resolve(), a.output.resolve()
    if dst == src or src in dst.parents:
        sys.exit("Choose an output folder outside the source folder.")
    files = sorted(p for p in src.rglob("*") if p.is_file() and p.suffix.lower() == ".fds")
    copied, skipped, failed, report, words = 0, 0, 0, [], set()
    for p in files:
        rel = p.relative_to(src)
        try:
            text, groups, hits = clean(p.read_bytes().decode("utf-8", errors="replace"))
        except ValueError as err:
            failed += 1
            report.append(f"NOT COPIED  {rel}: {err}")
            continue
        if a.stairs_only and not groups & STAIRS:
            skipped += 1
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        words |= {w for pair in re.findall(r"'([^'\n]*)'|\"([^\"\n]*)\"", text) for w in pair if w.strip()}
        copied += 1
        report.append(f"copied      {rel}  ({hits} personal items replaced inside records)")
    dst.mkdir(parents=True, exist_ok=True)
    report += ["", "Free text left in the copies. Check that no person is named here:", ""]
    report += sorted(words)
    (dst / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"{len(files)} .fds files found: {copied} copied, {skipped} without stairs skipped, "
          f"{failed} unreadable and not copied.")
    print(f"Now read {dst / 'report.txt'} before you upload anything.")


if __name__ == "__main__":
    main()
