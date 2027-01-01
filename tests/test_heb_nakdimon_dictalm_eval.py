"""Unit tests for the WO70 B9 Dicta-LM 3.0 anchor benchmark
(`benchmarks/heb_nakdimon_dictalm_eval.py`).

All Hebrew strings here are hand-built dummy forms; no corpus text is used.
The model download / generation path needs torch + transformers on GPU and is
exercised only on HF Jobs.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
for extra in (REPO / "src", REPO / "benchmarks"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import heb_nakdimon_anchor_eval as A  # noqa: E402
import heb_nakdimon_dictalm_eval as D  # noqa: E402

import harness.nakdimon as N  # noqa: E402

ALEF = "\u05d0"
BET = "\u05d1"
LAMED = "\u05dc"
SHIN = "\u05e9"
FINAL_MEM = "\u05dd"
QAMATS = "\u05b8"
SHVA = "\u05b0"
DAGESH = "\u05bc"


def _doc(source: str, name: str, text: str) -> N.GoldDoc:
    return N.GoldDoc(source=source, name=name, text=text)


# --- pinned anchor constants -------------------------------------------------


def test_pinned_dictalm_constants() -> None:
    assert D.DICTALM_MODEL_ID == "dicta-il/DictaLM-3.0-1.7B-Instruct"
    assert len(D.DICTALM_REVISION) == 40
    assert D.DICTALM_MODEL_SIZE == 3441185576
    assert len(D.DICTALM_FILES["model.safetensors"]) == 64
    assert "chat_template.jinja" in D.DICTALM_FILES
    assert D.PROMPT_INSTRUCTION.startswith("הוסף ניקוד")


def test_max_new_tokens_policy() -> None:
    assert D.max_new_tokens_for(0) == 64
    assert D.max_new_tokens_for(600) == 3 * 600 + 64
    assert D.max_new_tokens_for(10_000) == D.DICTALM_MAX_NEW_TOKENS_CAP


def test_prompt_text_puts_instruction_then_chunk() -> None:
    chunk = BET + LAMED + " " + SHIN + FINAL_MEM
    assert D.prompt_text(chunk) == D.PROMPT_INSTRUCTION + "\n\n" + chunk


# --- response extraction -----------------------------------------------------


def test_clean_response_strips_whitespace() -> None:
    assert D.clean_response("  " + BET + QAMATS + " \n") == BET + QAMATS


def test_clean_response_strips_one_wrapping_fence() -> None:
    raw = "```hebrew\n" + BET + QAMATS + "\n```"
    assert D.clean_response(raw) == BET + QAMATS
    raw = "```\n" + BET + "\n```\n"
    assert D.clean_response(raw) == BET


def test_clean_response_keeps_other_text_untouched() -> None:
    raw = "prefix\n" + BET + QAMATS
    assert D.clean_response(raw) == raw
    raw = "`" + BET + "`"
    assert D.clean_response(raw) == raw


# --- sentence-aware chunking -------------------------------------------------


def test_chunk_spans_single_chunk_when_fitting() -> None:
    text = "  " + BET + LAMED + "  " + SHIN + FINAL_MEM + "\n"
    spans = D.chunk_spans(text, budget=50)
    assert spans == [(2, len(text) - 1)]


def test_chunk_spans_empty_text() -> None:
    assert D.chunk_spans("   \n", budget=50) == []


def test_chunk_spans_prefers_sentence_boundaries() -> None:
    s1 = BET * 4 + "."
    s2 = LAMED * 4 + "!"
    s3 = SHIN * 4 + "?"
    text = s1 + " " + s2 + " " + s3
    spans = D.chunk_spans(text, budget=12)
    assert len(spans) == 2
    assert text[spans[0][0] : spans[0][1]] == s1 + " " + s2
    assert text[spans[1][0] : spans[1][1]] == s3
    for start, end in spans:
        assert end - start <= 12
        assert not text[start].isspace() and not text[end - 1].isspace()


def test_chunk_spans_falls_back_to_word_boundary_for_long_sentence() -> None:
    words = [BET * 4, LAMED * 4, SHIN * 4]  # no sentence punctuation
    text = " ".join(words)
    spans = D.chunk_spans(text, budget=9)
    assert len(spans) == 2
    assert [text[s:e] for s, e in spans] == [BET * 4 + " " + LAMED * 4, SHIN * 4]


def test_chunk_spans_splits_at_line_breaks() -> None:
    text = BET * 5 + "\n" + LAMED * 5
    spans = D.chunk_spans(text, budget=8)
    assert spans == [(0, 5), (6, 11)]


def test_chunk_spans_rejects_over_budget_word_and_bad_budget() -> None:
    with pytest.raises(ValueError):
        D.chunk_spans(BET * 10, budget=5)
    with pytest.raises(ValueError):
        D.chunk_spans(BET + " " + LAMED, budget=0)


def test_chunk_spans_roundtrip_through_stitch() -> None:
    text = " ".join(BET * 4 + "." if i % 2 == 0 else LAMED * 4 + "!" for i in range(6))
    spans = D.chunk_spans(text, budget=16)
    chunks = [text[s:e] for s, e in spans]
    assert A.stitch(text, spans, chunks) == text
    # spans are ordered, non-overlapping, and separated only by whitespace
    for (_, e1), (next_start, _) in zip(spans, spans[1:], strict=False):
        assert e1 <= next_start
        assert text[e1:next_start].isspace()


# --- document planning -------------------------------------------------------


def test_plan_document_strips_marks_and_chunks() -> None:
    text = BET + DAGESH + QAMATS + " " + SHIN + QAMATS + FINAL_MEM + "\n"
    doc = _doc("src", "0.txt", text)
    skeleton, spans = D.plan_document(doc, budget=50)
    assert skeleton == BET + " " + SHIN + FINAL_MEM
    assert spans == [(0, len(skeleton))]


def test_plan_document_rejects_marks_outside_the_model_set() -> None:
    doc = _doc("src", "0.txt", BET + "\u05bf" + " " + LAMED + SHVA)
    with pytest.raises(SystemExit):
        D.plan_document(doc)
