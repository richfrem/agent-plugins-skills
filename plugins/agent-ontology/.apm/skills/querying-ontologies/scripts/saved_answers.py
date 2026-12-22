"""
saved_answers.py
================

Purpose:
    Find saved questions that match a new one, check whether each saved answer
    may still be used, and save new answers. Saved answers are generated text:
    they can be reused, but they are never evidence for a new answer.

Key Input Dependencies:
    claim_search.py (visible claims), semantic_index.py (optional embeddings),
    <area>/answers.json, <area>/search-index/questions.npz.

Usage:
    python3 saved_answers.py match --manifest <area>/ontology-area.yaml --question "..."
    python3 saved_answers.py save  --manifest <area>/ontology-area.yaml --entry entry.json
    python3 saved_answers.py review-prompt --manifest <area>/ontology-area.yaml --id CQ1 --repo-root <repo> --out-dir <folder outside the area>

Script/Function Index:
    load_answers          read answers.json
    evidence_digest       hash of everything the cited claims say today
    check_answer          reasons a saved answer needs review, or None if it is hidden
    visible_questions     question wordings that may be compared or embedded
    match_questions       closest saved questions with scores and checks
    ask                   saved questions first, then claim search
    save_answer           validate, stamp and store one answer
    review_prompt         fill in the prompt that checks one saved or new answer
    main                  command line
"""

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import sys
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import claim_search
import semantic_index

ANSWERS_FILE = "answers.json"
MAX_CANDIDATES = 3
REVIEW_PROMPT = Path(__file__).resolve().parents[1] / "assets" / "answer-review-prompt.md"
NO_FILE_INDEX = "no search index was given; search the files listed in the area's sources.yaml by keyword"
REQUIRED_FIELDS = ("id", "question", "summary", "claim_ids")
ALLOWED_FIELDS = frozenset(
    "id cq_id title category previous_question question summary table bullets sections claim_ids "
    "gap_note improvements export_fingerprint evidence_digest generated_on generated_by status".split()
)
NOTICE = ("Saved answers are generated text, not evidence. Reuse one only if it asks the same thing and its "
          "claims still support it. Cite claims, never a saved answer.")


def load_answers(area_dir: Path) -> dict[str, Any]:
    """Return the answers document, or an empty one."""
    path = area_dir / ANSWERS_FILE
    if not path.exists():
        return {"schema_version": "1.0.0", "answers": []}
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("answers"), list):
        raise ValueError(f"{ANSWERS_FILE} must be an object with an `answers` list")
    return doc


# The export fingerprint ignores claim text, so record what the evidence said when the answer was saved.
def evidence_digest(claim_ids: list[str], corpus: dict[str, Any]) -> str:
    """Return a short hash of the cited claims' text, revisions, review state, conflicts and overrides."""
    rows = []
    for aid in sorted(set(claim_ids)):
        asn = corpus["claims"].get(aid)
        if asn is None:
            rows.append([aid, None])
            continue
        refs = sorted([str(r.get("source_id")), str(r.get("revision")), str(r.get("excerpt"))] for r in asn.get("evidence_refs", []))
        rows.append([aid, corpus["passages"][aid], refs, str(asn.get("review_state")), bool(asn.get("disputed")),
                     sorted(json.dumps(c, sort_keys=True) for c in corpus["conflicts"].get(aid, [])),
                     sorted(corpus["overridden"] & {str(asn.get("subject")), str(asn.get("object"))})])
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def check_answer(answer: dict[str, Any], corpus: dict[str, Any]) -> list[str] | None:
    """Return review reasons (empty means every automatic check passed), or None if it cites a hidden claim."""
    cited = [str(c) for c in answer.get("claim_ids") or []]
    if any(c not in corpus["claims"] and c not in corpus["superseded"] for c in cited):
        return None
    if not cited:
        return ["it cites no claims, so nothing supports it"]
    reasons = []
    if any(c in corpus["superseded"] for c in cited):
        reasons.append("a human override replaced a claim it cites")
    if answer.get("export_fingerprint") != corpus["export_metadata"].get("export_fingerprint"):
        reasons.append("the area has changed since it was saved; look for newer evidence")
    if not answer.get("evidence_digest"):
        reasons.append("it was saved without an evidence check; open its claims")
    elif answer["evidence_digest"] != evidence_digest(cited, corpus):
        reasons.append("the evidence it cites has changed since it was saved")
    claims = [corpus["claims"][c] for c in cited if c in corpus["claims"]]
    if any(corpus["overridden"] & {str(a.get("subject")), str(a.get("object"))} for a in claims):
        reasons.append("a person has ruled on a concept it covers; check that decision first")
    if any(a.get("disputed") or corpus["conflicts"].get(c) for c, a in zip([c for c in cited if c in corpus["claims"]], claims)):
        reasons.append("a claim it cites is disputed; both sides must be shown")
    if any(a.get("needs_re_review") for a in claims):
        reasons.append("the source of a claim it cites has a newer revision")
    return reasons


# Hidden answers are never compared, embedded, counted by name or shown.
def visible_questions(corpus: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], int]:
    """Return `(answers_by_id, wordings_by_id, withheld_count)`."""
    answers: dict[str, dict[str, Any]] = {}
    withheld = 0
    for answer in load_answers(corpus["manifest"].parent)["answers"]:
        if not isinstance(answer, dict) or not answer.get("id") or not answer.get("question"):
            continue
        reasons = check_answer(answer, corpus)
        if reasons is None:
            withheld += 1
        else:
            answers[str(answer["id"])] = {**answer, "review_reasons": reasons}
    wordings = {
        aid: list(dict.fromkeys(str(a[k]) for k in ("question", "previous_question") if a.get(k)))
        for aid, a in answers.items()
    }
    return answers, wordings, withheld


# Share of the rarer words and phrases two questions have in common, from 0 to 1.
def _keyword_scores(question: str, wordings: dict[str, list[str]]) -> dict[str, float]:
    """Return the best weighted word-and-phrase overlap per saved question."""
    docs = {(aid, i): set(claim_search._with_phrases(claim_search._terms(t)))
            for aid, texts in wordings.items() for i, t in enumerate(texts)}
    asked = set(claim_search._with_phrases(claim_search._terms(question)))
    seen = Counter(term for terms in docs.values() for term in terms)
    def weight(terms: set[str]) -> float:
        return sum(math.log(1 + (len(docs) + 1) / (seen[t] + 1)) for t in terms)

    best = dict.fromkeys(wordings, 0.0)
    for (aid, _i), terms in docs.items():
        total = weight(asked) + weight(terms)
        best[aid] = max(best[aid], 2 * weight(asked & terms) / total if total else 0.0)
    return best


def match_questions(question: str, corpus: dict[str, Any], index_dir: Path | None = None,
                    limit: int = MAX_CANDIDATES) -> dict[str, Any]:
    """Return the closest saved questions with exact, keyword and semantic scores."""
    answers, wordings, withheld = visible_questions(corpus)
    keyword = _keyword_scores(question, wordings)
    asked = claim_search.q._normalize_text(question)
    exact = {aid for aid, texts in wordings.items() if asked and asked in map(claim_search.q._normalize_text, texts)}
    semantic: dict[str, float] = {}
    reason = None
    if wordings:
        try:
            target = semantic_index.index_path(corpus["manifest"].parent, index_dir, semantic_index.QUESTIONS_FILE)
            semantic = semantic_index.score_texts(question, wordings, target)
        except semantic_index.IndexUnavailable as exc:
            reason = str(exc)
    phrases = claim_search.quoted_matches(question, wordings)
    order = sorted(wordings, key=lambda a: (a not in exact, a not in phrases, -(semantic.get(a, 0.0) + keyword[a]), a))
    candidates = []
    for aid in order[:limit]:
        answer = answers[aid]
        candidates.append({
            **({"exact_phrase": True} if aid in phrases else {}),
            "id": aid,
            "question": answer["question"],
            "scores": {"exact": aid in exact, "keyword": round(keyword[aid], 3),
                       "semantic": round(semantic[aid], 3) if aid in semantic else None},
            "same_question": "yes" if aid in exact else "confirm",
            "automatic_checks": "passed" if not answer["review_reasons"] else "review",
            "review_reasons": answer["review_reasons"],
            "status": answer.get("status"),
            "summary": answer.get("summary"),
            "gap_note": answer.get("gap_note"),
            "claim_ids": answer.get("claim_ids") or [],
        })
    return {"candidates": candidates, "saved_questions_compared": len(wordings), "withheld": withheld,
            "semantic_matching": reason is None, "fallback_reason": reason, "notice": NOTICE}


# One call for the whole flow, so the saved answers are never skipped by accident.
def ask(question: str, manifest: Path | None = None, repo: Path | None = None, area: str | None = None,
        also: list[str] | None = None, max_assertions: int = claim_search.q.DEFAULT_MAX_ASSERTIONS,
        strategy: str = "hybrid", index_dir: Path | None = None) -> dict[str, Any]:
    """Return saved candidates plus claim results, or only a verified exact match."""
    if not claim_search._terms(question):
        return {"ok": False, "status": "invalid_request", "message": "Ask needs a question."}
    corpus, err = claim_search.load_corpus(manifest, repo, area)
    if err is not None or corpus is None:
        return err or {"ok": False, "status": "missing_inputs", "message": "Unable to load the area."}
    try:
        saved = match_questions(question, corpus, index_dir)
    except (OSError, ValueError) as exc:
        saved = {"candidates": [], "saved_questions_compared": 0, "withheld": 0, "semantic_matching": False,
                 "fallback_reason": f"{ANSWERS_FILE} could not be read: {exc}", "notice": NOTICE}
    top = saved["candidates"][0] if saved["candidates"] else None
    packet = {"ok": True, "op": "ask", "question": question, "saved_answers": saved,
              "export_metadata": corpus["export_metadata"]}
    if top and top["same_question"] == "yes" and top["automatic_checks"] == "passed":
        return {**packet, "next_step": "reuse_saved_answer", "claims": None}
    claims = claim_search.search_claims(question, max_assertions=max_assertions, strategy=strategy,
                                        index_dir=index_dir, also=also, corpus=corpus)
    if not claims.get("ok"):
        return claims
    return {**packet, "next_step": "confirm_a_candidate_or_answer_from_claims" if top else "answer_from_claims",
            "claims": claims}


def format_ask(packet: dict[str, Any]) -> str:
    """Return a short text view of an `ask` or `match` packet."""
    if not packet.get("ok"):
        return f"ERROR ({packet.get('status')}): {packet.get('message')}"
    saved = packet["saved_answers"]
    lines = [f"Next step: {packet['next_step']}", f"Saved questions compared: {saved['saved_questions_compared']}"]
    if saved["fallback_reason"]:
        lines.append(f"Word matching only: {saved['fallback_reason']}")
    for item in saved["candidates"]:
        s = item["scores"]
        lines.append(f"- {item['id']} [exact={s['exact']} keyword={s['keyword']} semantic={s['semantic']}] {item['question']}")
        lines.append(f"  checks {item['automatic_checks']}" + "".join(f"; {r}" for r in item["review_reasons"]))
    if packet.get("claims"):
        lines.append(claim_search.format_search(packet["claims"]))
    return "\n".join(lines)


def _problems(entry: Any, answers: list[Any], corpus: dict[str, Any], shown: set[str]) -> list[str]:
    """Return why an entry cannot be saved."""
    if not isinstance(entry, dict):
        return ["the entry must be a JSON object"]
    found = [f"missing `{k}`" for k in REQUIRED_FIELDS if not entry.get(k)]
    found += [f"unknown field `{k}`" for k in sorted(set(entry) - ALLOWED_FIELDS)]
    if entry.get("status", "llm_generated") != "llm_generated":
        found.append("only a person can mark an answer validated")
    cited = entry.get("claim_ids")
    if not isinstance(cited, list):
        return [*found, "`claim_ids` must be a list"]
    if any(str(c) not in corpus["claims"] for c in cited):
        found.append("a cited claim is unknown, hidden or replaced by an override")
    asked = claim_search.q._normalize_text(str(entry.get("question", "")))
    for old in (a for a in answers if isinstance(a, dict)):
        if old.get("id") == entry.get("id"):
            if old.get("status") == "validated":
                found.append("a validated answer is never overwritten")
        elif claim_search.q._normalize_text(str(old.get("question", ""))) == asked:
            found.append(f"the same question is already saved as {old['id']}; update that entry" if old.get("id") in shown
                         else "the same question already has an entry that is not visible at this classification")
    return found


# Stamp the evidence so later changes are noticed, then refresh only the question embeddings.
def save_answer(entry: Any, manifest: Path, index_dir: Path | None = None) -> dict[str, Any]:
    """Add or update one generated answer and refresh `questions.npz`."""
    corpus, err = claim_search.load_corpus(manifest)
    if err is not None or corpus is None:
        return err or {"ok": False, "status": "missing_inputs", "message": "Unable to load the area."}
    path = corpus["manifest"].parent / ANSWERS_FILE
    try:
        doc = load_answers(path.parent)
    except (OSError, ValueError) as exc:
        return {"ok": False, "status": "invalid_answers_file", "message": str(exc)}
    problems = _problems(entry, doc["answers"], corpus, set(visible_questions(corpus)[0]))
    if problems:
        return {"ok": False, "status": "invalid_entry", "message": "; ".join(problems)}
    stamped = {**entry, "generated_on": entry.get("generated_on") or date.today().isoformat(),
               "generated_by": entry.get("generated_by") or "llm", "status": "llm_generated",
               "export_fingerprint": corpus["export_metadata"].get("export_fingerprint"),
               "evidence_digest": evidence_digest([str(c) for c in entry["claim_ids"]], corpus)}
    ids = [a.get("id") if isinstance(a, dict) else None for a in doc["answers"]]
    updated = stamped["id"] in ids
    if updated:
        doc["answers"][ids.index(stamped["id"])] = stamped
    else:
        doc["answers"].append(stamped)
    # Keep the file's own escaping, so saving one answer does not rewrite the others.
    escaped = path.exists() and "\\u" in (raw := path.read_text(encoding="utf-8")) and raw.isascii()
    handle, tmp = tempfile.mkstemp(dir=path.parent, suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(json.dumps(doc, indent=2, ensure_ascii=bool(escaped)) + "\n")
        if path.exists():
            os.chmod(tmp, path.stat().st_mode & 0o777)
        else:
            os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return {"ok": True, "status": "updated" if updated else "added", "id": stamped["id"],
            "question_index": refresh_questions(corpus, index_dir)}


def refresh_questions(corpus: dict[str, Any], index_dir: Path | None = None, download: bool = False) -> str:
    """Embed new or changed questions only; report rather than fail when embeddings are not set up."""
    target = semantic_index.index_path(corpus["manifest"].parent, index_dir, semantic_index.QUESTIONS_FILE)
    try:
        meta = semantic_index.build_index(visible_questions(corpus)[1], corpus["ceiling"], target, download)
    except semantic_index.IndexUnavailable as exc:
        return f"not refreshed, word matching will be used: {exc}"
    return f"refreshed ({meta['embedded']} newly embedded)"


# One command fills the prompt, so every check runs the same way.
def review_prompt(
    manifest: Path, repo_root: Path, out_dir: Path, answer_id: str | None, question: str | None, file_search: str | None
) -> dict[str, Any]:
    """Write `prompt.md`, `node_ids.txt` and `cqs.txt` for checking one answer to `out_dir`."""
    import ingest_claims

    corpus, err = claim_search.load_corpus(manifest)
    if err is not None or corpus is None:
        return err or {"ok": False, "status": "missing_inputs", "message": "Unable to load the area."}
    manifest, repo_root, out_dir = manifest.resolve(), repo_root.resolve(), out_dir.resolve()
    if out_dir.is_relative_to(manifest.parent):
        return {"ok": False, "status": "invalid_out_dir", "message": "use a folder outside the area"}
    saved = None
    if answer_id:
        shown = visible_questions(corpus)[0]
        saved = next((a for a in load_answers(manifest.parent)["answers"] if a.get("id") == answer_id and answer_id in shown), None)
        if saved is None:
            return {"ok": False, "status": "not_found", "message": f"no visible saved answer {answer_id}"}
        question = saved["question"]
    block = re.search(r"```text\n(.*?)\n```", REVIEW_PROMPT.read_text(encoding="utf-8"), re.S)
    if block is None:
        raise ValueError(f"no prompt block in {REVIEW_PROMPT.name}")
    python, scripts = shlex.quote(sys.executable), Path(__file__).resolve().parent
    values = {
        "repo": str(repo_root), "output_dir": str(out_dir), "question": str(question),
        "saved_entry": json.dumps(saved, indent=1, ensure_ascii=False) if saved else "none",
        "claim_search": f"{python} {shlex.quote(str(scripts / 'query_ontology.py'))} --manifest {shlex.quote(str(manifest))} --op ask --query",
        "file_search": f'{file_search} "WORDS"' if file_search else NO_FILE_INDEX,
        "claim_check": f"{python} {shlex.quote(str(Path(ingest_claims.__file__).resolve()))} verify --repo-root {shlex.quote(str(repo_root))} --extraction",
    }
    # One pass, so braces inside a saved answer are left alone.
    text = re.sub(r"\{(" + "|".join(values) + r")\}", lambda m: values[m[1]], block[1])
    ingest_claims.write_context(manifest, out_dir)
    (out_dir / "prompt.md").write_text(text + "\n", encoding="utf-8")
    return {"ok": True, "status": "written", "prompt": str(out_dir / "prompt.md"), "saved_status": saved.get("status") if saved else None}


def main(argv: list[str] | None = None) -> int:
    """Match a question, save an answer or write a review prompt."""
    parser = argparse.ArgumentParser(description="Match and save answers in answers.json.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("match", "save"):
        sub = commands.add_parser(name)
        sub.add_argument("--manifest", required=True, type=Path)
        sub.add_argument("--index-dir", type=Path, help="Default: <area>/search-index")
        sub.add_argument("--question" if name == "match" else "--entry", required=True,
                         help="New question" if name == "match" else "JSON file holding one answer, or - for stdin")
    review = commands.add_parser("review-prompt", help="Fill in the prompt that checks one answer")
    review.add_argument("--manifest", required=True, type=Path)
    which = review.add_mutually_exclusive_group(required=True)
    which.add_argument("--id", help="Saved answer to check")
    which.add_argument("--question", help="New question to answer")
    review.add_argument("--repo-root", required=True, type=Path)
    review.add_argument("--out-dir", required=True, type=Path, help="Folder outside the area for the prompt and the result")
    review.add_argument("--file-search", help="Command that searches the source files; the words are added at the end")
    args = parser.parse_args(argv)
    if args.command == "review-prompt":
        try:
            packet = review_prompt(args.manifest, args.repo_root, args.out_dir, args.id, args.question, args.file_search)
        except (OSError, ValueError) as exc:
            packet = {"ok": False, "status": "not_written", "message": str(exc)}
    elif args.command == "save":
        try:
            raw = sys.stdin.read() if args.entry == "-" else Path(args.entry).read_text(encoding="utf-8")
            packet = save_answer(json.loads(raw), args.manifest, args.index_dir)
        except (OSError, ValueError) as exc:
            packet = {"ok": False, "status": "invalid_entry", "message": str(exc)}
    else:
        corpus, err = claim_search.load_corpus(args.manifest)
        try:
            packet = err or {"ok": True, "op": "match", **match_questions(args.question, corpus, args.index_dir)}
        except (OSError, ValueError) as exc:
            packet = {"ok": False, "status": "invalid_answers_file", "message": str(exc)}
    print(json.dumps(packet, indent=2, ensure_ascii=False))
    return 0 if packet.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
