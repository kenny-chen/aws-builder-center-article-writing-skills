"""Count words, sentences, voice, and Flesch-Kincaid for article.md.

Syllables come from the CMU pronouncing dictionary, then Pyphen en_US.
Grade stays unchecked if either import fails.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTICLE = ROOT / "article.md"

BUDGETS = {
    "Opening": 350,
    "Quick conclusion": 200,
    "What You Will Build": 300,
    "Design choices": 500,
    "Implementation": 1400,
    "Validation method": 600,
    "Measured results": 750,
    "Failures and fixes": 350,
    "Limits": 250,
    "Clean up": 150,
    "Takeaway": 150,
}

PASSIVE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being)\b(?:\s+(?:not|never|also|already|still|then)){0,2}\s+"
    r"(?:measured|stored|delivered|retried|deleted|charged|moved|called|configured|"
    r"enabled|used|processed|returned|raised|treated|kept|held|known|shown|made|seen|"
    r"done|left|built|found|paid|given|taken|written|chosen|required|"
    r"expected|compared|rejected|named|marked|blocked|counted|billed|encrypted|"
    r"destroyed|created|invoked|received|hidden|skipped|failed|fixed|tested|limited|"
    r"modeled|described|recommended|introduced|preserved|reduced|handled|triggered|"
    r"deployed|assumed|defined|reported|recorded|captured|rendered|listed|checked|"
    r"saved|started|stopped|finished|completed|duplicated|accepted|advanced|"
    r"consumed|ingested|prorated|attached|granted|denied|scoped|scheduled|"
    r"packaged|uploaded|quoted|divided|rounded|confirmed|expired)\b",
    re.I,
)
WORD = re.compile(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)?")
FENCE = re.compile(r"```.*?```", re.S)


def strip_code(text: str) -> str:
    return FENCE.sub(" ", text)


def words(text: str) -> list[str]:
    return WORD.findall(text)


def sentences(text: str) -> list[str]:
    protected = re.sub(r"(?<=\d)\.(?=\d)", "<DEC>", text)
    parts = re.split(r"[.!?]+", protected)
    return [part.strip() for part in parts if WORD.search(part)]


def passive(sentence: str) -> bool:
    return PASSIVE.search(sentence) is not None


def paragraphs(text: str) -> list[str]:
    blocks = []
    for block in re.split(r"\n\s*\n", text):
        kept = []
        for line in block.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("![") or stripped.startswith("|"):
                continue
            kept.append(stripped)
        if kept:
            blocks.append(" ".join(kept))
    return blocks


def section_map(text: str) -> tuple[str, dict[str, str]]:
    title = ""
    sections: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        if line.startswith("## "):
            if current is not None:
                sections[current] = "\n".join(buf)
            current = line[3:].strip()
            buf = []
            continue
        if current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf)
    return title, sections


# Letter names for tokens Pyphen leaves as one piece. These are spoken syllables.
SPOKEN = {
    "SQS": 3,
    "AWS": 3,
    "UUID": 4,
    "DLQ": 3,
    "HTTP": 4,
    "IAM": 3,
    "KMS": 3,
    "JSON": 2,
    "CSV": 3,
    "API": 3,
    "USD": 3,
    "CLI": 3,
    "YAML": 2,
    "FIFO": 2,
    "GB": 2,
    "CPU": 3,
    "OK": 2,
    "SHA": 1,
    "DynamoDB": 5,
    "S3": 2,
    "EC2": 3,
    "VPC": 3,
    "EBS": 3,
    "HFT": 3,
    "AMI": 3,
    "NLB": 3,
    "TCP": 3,
    "HMAC": 4,
    "AZ": 2,
}


def _phone_syllables(phones: list[str]) -> int:
    return sum(1 for phone in phones if phone[-1].isdigit())


def _integer_syllables(value: int) -> int:
    """Spoken English syllables for a non-negative integer."""

    ones = {
        0: 2,
        1: 1,
        2: 1,
        3: 1,
        4: 1,
        5: 1,
        6: 1,
        7: 2,
        8: 1,
        9: 1,
        10: 1,
        11: 3,
        12: 2,
        13: 2,
        14: 2,
        15: 2,
        16: 2,
        17: 3,
        18: 2,
        19: 2,
    }
    tens = {20: 2, 30: 2, 40: 2, 50: 2, 60: 2, 70: 3, 80: 2, 90: 2}
    if value < 20:
        return ones[value]
    if value < 100:
        ten, rest = divmod(value, 10)
        return tens[ten * 10] + (ones[rest] if rest else 0)
    if value < 1000:
        hundred, rest = divmod(value, 100)
        total = ones[hundred] + 2
        return total + (_integer_syllables(rest) if rest else 0)
    if value < 1_000_000:
        thousand, rest = divmod(value, 1000)
        total = _integer_syllables(thousand) + 2
        return total + (_integer_syllables(rest) if rest else 0)
    if value < 1_000_000_000:
        million, rest = divmod(value, 1_000_000)
        total = _integer_syllables(million) + 2
        return total + (_integer_syllables(rest) if rest else 0)
    billion, rest = divmod(value, 1_000_000_000)
    total = _integer_syllables(billion) + 2
    return total + (_integer_syllables(rest) if rest else 0)


def _digit_token_syllables(token: str) -> int:
    if token.startswith("0") and len(token) > 1:
        return sum(_integer_syllables(int(digit)) for digit in token)
    return _integer_syllables(int(token))


def syllable_counter():
    """Count spoken syllables.

    Words in the CMU dictionary use that pronunciation.
    Acronyms use letter names. Everything else uses Pyphen.
    """

    try:
        import cmudict
        import pyphen
    except ImportError:
        return None
    pronunciations = cmudict.dict()
    dic = pyphen.Pyphen(lang="en_US")

    def count(word: str) -> int:
        if word.isdigit():
            return _digit_token_syllables(word)
        if word in SPOKEN:
            return SPOKEN[word]
        spoken = pronunciations.get(word.lower())
        if spoken:
            return _phone_syllables(spoken[0])
        pieces = [part for part in dic.inserted(word).split("-") if part]
        return max(1, len(pieces))

    return count


def main() -> None:
    raw = ARTICLE.read_text(encoding="utf-8")
    title, sections = section_map(raw)
    title_words = words(title)
    counter = syllable_counter()
    prose_parts = []
    report = {
        "title": title,
        "title_words": len(title_words),
        "sections": {},
        "syllable_method": "cmu-dict-plus-acronyms-plus-pyphen" if counter is not None else "unchecked",
    }
    for name, body in sections.items():
        plain = strip_code(body)
        prose = paragraphs(plain)
        prose_text = " ".join(prose)
        prose_words = words(prose_text)
        prose_sentences = sentences(prose_text)
        report["sections"][name] = {
            "prose_words": len(prose_words),
            "budget": BUDGETS.get(name),
            "gap": None if name not in BUDGETS else len(prose_words) - BUDGETS[name],
            "paragraphs": len(prose),
            "code_words": len(words(body)) - len(prose_words),
        }
        prose_parts.append(prose_text)
    all_prose = " ".join(prose_parts)
    all_words = words(all_prose)
    all_sentences = sentences(all_prose)
    all_paragraphs = paragraphs(strip_code("\n\n".join(sections.values())))
    # Recount paragraphs from each section so headings do not glue sections.
    paragraph_count = sum(item["paragraphs"] for item in report["sections"].values())
    paragraph_words = []
    for body in sections.values():
        for para in paragraphs(strip_code(body)):
            paragraph_words.append(len(words(para)))
    flagged = [sentence for sentence in all_sentences if passive(sentence)]
    sentence_lengths = [len(words(sentence)) for sentence in all_sentences]
    report["body_prose_words"] = len(all_words)
    report["sentences"] = len(all_sentences)
    report["paragraphs"] = paragraph_count
    report["avg_sentence_words"] = round(sum(sentence_lengths) / len(sentence_lengths), 2) if sentence_lengths else None
    report["avg_paragraph_words"] = round(sum(paragraph_words) / len(paragraph_words), 2) if paragraph_words else None
    report["passive_sentences"] = len(flagged)
    report["active_share"] = round(1 - (len(flagged) / len(all_sentences)), 4) if all_sentences else None
    report["passive_examples"] = flagged[:30]
    if counter is None:
        report["flesch_kincaid_grade"] = "unchecked"
        report["syllables_per_word"] = "unchecked"
    else:
        syllable_total = sum(counter(word) for word in all_words)
        report["syllables"] = syllable_total
        report["syllables_per_word"] = round(syllable_total / len(all_words), 3)
        grade = 0.39 * (len(all_words) / len(all_sentences)) + 11.8 * (syllable_total / len(all_words)) - 15.59
        report["flesch_kincaid_grade"] = round(grade, 2)
    path = ROOT / "results" / "style.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in report if k != "passive_examples"}, indent=2))
    print("PASSIVE")
    for sentence in flagged[:40]:
        print("-", sentence[:180])
    if report["title_words"] < 12 or report["title_words"] > 18:
        sys.exit(2)


if __name__ == "__main__":
    main()
