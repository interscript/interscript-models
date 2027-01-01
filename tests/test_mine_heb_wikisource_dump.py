"""WO48b he-wikisource dump miner — synthetic strings only (no corpus text)."""

from __future__ import annotations

import bz2
import hashlib
import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import mine_heb_wikisource_dump as M  # noqa: E402

LETTERS = "אבגדהוזחטיכלמנסעפצקרשת"
QAMATS = "\u05b8"
DAGESH = "\u05bc"
METEG = "\u05bd"
MAQAF = "\u05be"
PASEQ = "\u05c0"
SOF_PASUQ = "\u05c3"
CANTILLATION = "\u0591"
QAMATS_QATAN = "\u05c7"


def _dense_sentence(seed: int = 0, n_marked: int = 18, n_unmarked: int = 4, end: str = ".") -> str:
    """Deterministic pointed sentence: n_marked letters carry qamats."""
    words = []
    for i in range(n_marked):
        words.append(LETTERS[(i + seed) % len(LETTERS)] + QAMATS)
    for i in range(n_unmarked):
        words.append(LETTERS[(i + seed + 7) % len(LETTERS)])
    return " ".join(words) + end


def _page_xml(
    pages: list[dict], media_ns: str = "http://www.mediawiki.org/xml/export-0.11/"
) -> str:
    parts = [
        f'<mediawiki xmlns="{media_ns}" version="0.11" xml:lang="he">'
        "<siteinfo><sitename>t</sitename></siteinfo>"
    ]
    for i, page in enumerate(pages):
        redirect = '<redirect title="X"/>' if page.get("redirect") else ""
        parts.append(
            f"<page><title>{escape(page['title'])}</title>"
            f"<ns>{page.get('ns', 0)}</ns><id>{i + 1}</id>{redirect}"
            f"<revision><id>{100 + i}</id>"
            f"<text>{escape(page['text'])}</text></revision></page>"
        )
    parts.append("</mediawiki>")
    return "".join(parts)


def _write_dump(path: Path, pages: list[dict]) -> Path:
    path.write_bytes(bz2.compress(_page_xml(pages).encode("utf-8")))
    return path


def _write_crown(path: Path, rows: list[dict]) -> Path:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )
    return path


# --- mark sets / Hebrew helpers ---------------------------------------------


def test_mark_sets_match_crown_convention_and_harness() -> None:
    from build_heb_eval_clean_subset import HEB_MARKS

    assert M.HEB_MARKS == HEB_MARKS
    assert len(M.HEB_MARKS) == 18
    assert MAQAF in M.HEB_MARKS
    assert QAMATS_QATAN not in M.HEB_MARKS
    # density set: HEB_MARKS minus maqaf plus qamats qatan
    assert (HEB_MARKS - {MAQAF}) | {QAMATS_QATAN} == M.NIQQUD_DENSITY_MARKS
    try:
        from harness import nakdimon

        assert M.HEB_MARKS == nakdimon.NIQQUD_MARKS
    except ImportError:  # pragma: no cover - numpy is a project dependency
        pass


def test_niqqud_stats_counts_letters_and_marked_letters() -> None:
    # 4 letters: alef+qamats (marked), bet+dagesh+holam (one marked letter),
    # gimel+meteg (marked), dalet+maqaf (maqaf is not niqqud -> unmarked)
    text = "\u05d0" + QAMATS + " \u05d1" + DAGESH + "\u05b9" + " \u05d2" + METEG + " \u05d3" + MAQAF
    letters, marked = M.niqqud_stats(text)
    assert (letters, marked) == (4, 3)
    assert M.vocalization_fraction(letters, marked) == 0.75


def test_niqqud_stats_ignores_cantillation_and_paseq_counts_qamats_qatan() -> None:
    # cantillation only -> not marked; paseq is not niqqud; qamats qatan counts
    canto_only = "\u05d0" + CANTILLATION
    assert M.niqqud_stats(canto_only) == (1, 0)
    paseq_only = "\u05d0" + PASEQ
    assert M.niqqud_stats(paseq_only) == (1, 0)
    qatan = "\u05ea" + QAMATS_QATAN
    assert M.niqqud_stats(qatan) == (1, 1)


def test_strip_cantillation_and_strip_marks_crown_skeleton() -> None:
    pointed = "שָׁלוֹם־עוֹלָם תׇּכְנִית"
    assert M.strip_cantillation(CANTILLATION + pointed) == pointed
    # maqaf is stripped (words join); qamats qatan is kept (crown convention)
    sk = M.strip_marks(pointed)
    assert MAQAF not in sk and QAMATS_QATAN in sk
    assert sk == "שלוםעולם תׇכנית"


def test_hebrew_fraction_excludes_combining_marks() -> None:
    # 2 letters, 2 marks, 1 space: base chars = 2 letters + 1 space -> 2 base
    text = "\u05d0" + QAMATS + " \u05d1" + DAGESH
    assert M.hebrew_fraction(text, 2) == 1.0
    mixed = "abc " + "\u05d0" + QAMATS + " \u05d1"
    assert M.hebrew_fraction(mixed, 2) == 0.4


# --- wikitext cleaning ------------------------------------------------------


def test_clean_wikitext_flattens_content_templates_drops_metadata() -> None:
    wt = (
        "<!-- comment --><noinclude>{{כותרת עליונה|א|ב}}</noinclude>"
        "<קטע התחלה=א/>{{מ:ספר חדש|בראשית}}{{מ:פסוק|בראשית|א|א|סדר=א}}"
        "<קטע סוף=סימן/>{{מ:אות-ג|בְּ}}רֵאשִׁית בָּרָא אֱלֹהִים."
        "{{נוסח|שָׁלוֹם עוֹלָם|2=הערה}} '''[[בראשית|ספר]]''' [[w:X|חוץ]] "
        "&amp; <br>שֵׁנִי{{ש}}שְׁלִישִׁי<ref>הערה</ref>"
        '{| class="wikitable"\n| טבלה\n|}'
    )
    cleaned = M.clean_wikitext(wt)
    assert cleaned == ("בְּרֵאשִׁית בָּרָא אֱלֹהִים.שָׁלוֹם עוֹלָם ספר חוץ &\nשֵׁנִי\nשְׁלִישִׁי")
    assert "{{" not in cleaned and "[[" not in cleaned and "<" not in cleaned


def test_clean_wikitext_drops_parser_functions_and_handles_headings() -> None:
    wt = "==הָאַרְיֵה==\n{{#קיים:א}}\n* פריט [[קטגוריה:א]]\nשורה"
    cleaned = M.clean_wikitext(wt)
    assert cleaned == "הָאַרְיֵה\nפריט\nשורה"


def test_clean_wikitext_content_named_args_and_drop_templates() -> None:
    wt = (
        "{{צ|סוג=psuq2|תוכן=שָׁלוֹם}} ו{{דקדוק|מילה=בְּ/רֵאשִׁית|יסוד=b/7225}}"
        "{{דקדוק|מילה=וְ/הָ/אָרֶץ|יסוד=c/d/776}}"
        "{{הערה|הערת שוליים מְנֻקֶּדֶת}}"
        "{{מקור|מקור מְנֻקָּד}}"
        "{{רפרן|רֶפְרֵן|הזחה=2}}"
        "{{כותרת|1=שָׁלוֹם}}"
    )
    cleaned = M.clean_wikitext(wt)
    assert cleaned == "שָׁלוֹם ובְּרֵאשִׁיתוְהָאָרֶץ רֶפְרֵןשָׁלוֹם"
    assert "הערת" not in cleaned and "מקור" not in cleaned


def test_split_sentences_period_and_sof_pasuq() -> None:
    line = "בָּרָא אֱלֹהִים. וַיֹּאמֶר אֱלֹהִים׃ יְהִי אוֹר?"
    assert M.split_sentences(line) == [
        "בָּרָא אֱלֹהִים.",
        "וַיֹּאמֶר אֱלֹהִים׃",
        "יְהִי אוֹר?",
    ]


def test_analysed_sentence_drops_cantillation_and_counts_it() -> None:
    raw = "\u05d1" + QAMATS + CANTILLATION + " \u05d2" + QAMATS
    rec = M.analysed_sentence(raw)
    assert rec["canto"] == 1
    assert CANTILLATION not in rec["tgt"]
    assert rec["letters"] == 2
    assert rec["marked"] == 2


def test_title_suffix() -> None:
    assert M.title_suffix("בראשית א/ניקוד") == "ניקוד"
    assert M.title_suffix("בראשית א/טעמים") == "טעמים"
    assert M.title_suffix("תפילה") == "(root)"


def test_leftover_markup_guard() -> None:
    assert M.has_leftover_markup("{{x}}")
    assert M.has_leftover_markup("טבלה={ }|")
    assert M.has_leftover_markup("[[קישור]]")
    assert M.has_leftover_markup("לְ/אָסָף")  # OSHB morpheme slash
    assert M.has_leftover_markup("מִצְ תָי/ו")
    assert not M.has_leftover_markup("כָּל כּוֹכְבֵי / לְךָ יָשִׁירוּ")
    assert not M.has_leftover_markup("שָׁלוֹם עוֹלָם.")


# --- dedupe / contamination --------------------------------------------------


def test_row_hashes_near_dedupe_ignores_meteg_and_final_punctuation() -> None:
    plain = _dense_sentence(seed=3, end=".")
    variant = _dense_sentence(seed=3, end=".")
    # add meteg after the first pointed letter and swap the final punctuation
    variant = variant.replace(QAMATS, QAMATS + METEG, 1)[:-1] + SOF_PASUQ
    h1 = M.row_hashes(M.strip_marks(plain), plain)
    h2 = M.row_hashes(M.strip_marks(variant), variant)
    assert h1["exact"] != h2["exact"]
    assert h1["near"] == h2["near"]


def test_contamination_exact_window_and_miss() -> None:
    base = _dense_sentence(seed=5, n_marked=40, n_unmarked=10, end=".")
    sk = M.strip_marks(base)
    idx = M.ContaminationIndex()
    idx.add_eval_text(sk)
    h = M.row_hashes(sk, base)
    assert idx.hit(h["src_key"], h["src_letter"]) == "exact"

    # long enough for 40-char windows; shares the prefix windows only
    words = base.split()
    changed = " ".join(words[:-1] + [LETTERS[0] + QAMATS])
    changed_sk = M.strip_marks(changed)
    h_changed = M.row_hashes(changed_sk, changed)
    assert h_changed["src_key"] not in idx.exact
    assert idx.hit(h_changed["src_key"], h_changed["src_letter"]) == "window"

    other = _dense_sentence(seed=11, n_marked=40, n_unmarked=10, end=".")
    other_sk = M.strip_marks(other)
    h_other = M.row_hashes(other_sk, other)
    assert idx.hit(h_other["src_key"], h_other["src_letter"]) is None


# --- summaries ---------------------------------------------------------------


def test_density_and_letter_fraction_summaries() -> None:
    dense = _dense_sentence(seed=1, n_marked=18, n_unmarked=4)
    sparse = " ".join([LETTERS[0] + QAMATS] + [LETTERS[1]] * 19)
    ds = M.density_summary([dense, sparse])
    assert ds["rows"] == 2
    assert ds["density_max"] == round(18 / 22, 4)
    assert ds["density_min"] == round(1 / 20, 4)
    assert ds["pass_by_threshold"]["0.85"] == 0
    assert ds["pass_by_threshold"]["0.55"] == 1
    lf = M.letter_fraction_summary([dense])
    assert lf["rows"] == 1 and lf["min"] == round(22 / 23, 4)


# --- shards / manifest -------------------------------------------------------


def test_write_shards_and_sums_roundtrip(tmp_path: Path) -> None:
    rows = [
        {"src": "אב", "tgt": "אַב", "title": "t", "pageid": i, "revid": 10 + i} for i in range(5)
    ]
    shards, sums = M._write_shards(tmp_path, rows, 2)
    assert len(shards) == 2
    assert sum(s["rows"] for s in shards) == 5
    seen = []
    for s in shards:
        path = tmp_path / s["path"]
        blob = path.read_bytes()
        assert hashlib.sha256(blob).hexdigest() == s["sha256"]
        assert len(blob) == s["bytes"]
        seen.extend(json.loads(x) for x in blob.decode("utf-8").splitlines())
    assert [r["pageid"] for r in seen] == [0, 1, 2, 3, 4]
    assert sums.count("\n") == 2
    for line in sums.splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest


# --- dump iteration ----------------------------------------------------------


def test_iter_dump_pages_parses_fields_and_redirect(tmp_path: Path) -> None:
    dump = _write_dump(
        tmp_path / "d.xml.bz2",
        [
            {"title": "בראשית א/ניקוד", "text": "שָׁלוֹם", "ns": 0},
            {"title": "הפניה", "text": "#הפניה [[x]]", "ns": 0},
            {"title": "תבנית:X", "text": "{{x}}", "ns": 10},
            {"title": "r", "text": "redirect", "ns": 0, "redirect": True},
        ],
    )
    pages = list(M.iter_dump_pages(dump))
    assert [p["title"] for p in pages] == [
        "בראשית א/ניקוד",
        "הפניה",
        "תבנית:X",
        "r",
    ]
    assert pages[1]["revid"] == "101"
    assert not pages[0]["redirect"] and pages[3]["redirect"]
    assert M.is_redirect(pages[1]) and M.is_redirect(pages[3])
    assert not M.is_redirect(pages[0])


# --- end-to-end (synthetic dump) ---------------------------------------------


def test_mine_dump_end_to_end_dedupe_drop_contam_and_manifest(tmp_path: Path) -> None:
    dup_sentence = _dense_sentence(seed=2)
    contam_sentence = _dense_sentence(seed=9)
    canto_sentence = _dense_sentence(seed=4)[:-1] + CANTILLATION + "."
    meteg_variant = _dense_sentence(seed=2, end=".")
    meteg_variant = meteg_variant.replace(QAMATS, QAMATS + METEG, 1)[:-1] + SOF_PASUQ

    dup_first, dup_rest = dup_sentence.split(" ", 1)
    pages = [
        {
            "title": "בראשית א/ניקוד",
            "ns": 0,
            "text": (
                "{{מ:אות-ג|"
                + dup_first
                + "}} "
                + dup_rest
                + "\n"
                + contam_sentence
                + "\n"
                + canto_sentence
            ),
        },
        {"title": "שיר", "ns": 0, "text": dup_sentence + "<br>" + meteg_variant},
        {"title": "הפניה", "ns": 0, "text": "#REDIRECT [[x]]"},
        {"title": "תבנית:X", "ns": 10, "text": dup_sentence},
    ]
    dump = _write_dump(tmp_path / "dump.xml.bz2", pages)
    crown_rows = [
        {
            "src": M.strip_marks(contam_sentence),
            "tgt": contam_sentence,
        }
    ]
    crown_path = _write_crown(tmp_path / "test.jsonl", crown_rows)
    crown_src, crown_tgt, crown_meta = M.load_crown_test(crown_path)
    assert len(crown_src) == 1 and len(crown_tgt) == 1

    out = tmp_path / "out"
    manifest = M.mine_dump(
        dump,
        crown_src,
        [],
        crown_meta,
        {"docs": 0, "sources": 0, "manifest_sha256": "0" * 64, "commit": "c"},
        out,
        voc_frac=0.55,
        min_letters=20,
        n_shards=2,
    )
    counts = manifest["counts"]
    assert counts["ns0_pages"] == 3
    assert counts["redirects"] == 1
    assert counts["drop_contam_exact"] == 1
    assert counts["drop_dup_exact"] == 1  # identical sentence on the song page
    assert counts["drop_dup_near"] == 1  # meteg + final-punctuation variant
    assert counts["kept"] == 2  # dup_sentence + canto_sentence
    assert counts["canto_marks_stripped"] == 1
    assert manifest["totals"]["rows"] == 2
    assert manifest["source"]["license"] == "CC BY-SA 4.0"
    assert manifest["source"]["snapshot"] == M.SNAPSHOT
    assert manifest["status"].startswith("candidate")

    # shards contain the kept rows; tgt is cantillation-free; src is the skeleton
    rows = []
    for shard in manifest["shards"]:
        for line in (out / shard["path"]).read_text(encoding="utf-8").splitlines():
            rows.append(json.loads(line))
    assert len(rows) == 2
    for row in rows:
        assert set(row) == {"src", "tgt", "title", "pageid", "revid"}
        assert CANTILLATION not in row["tgt"]
        assert row["src"] == M.strip_marks(row["tgt"])

    # manifest is counts-only: no kept corpus text appears in it
    manifest_text = (out / "manifest.json").read_text(encoding="utf-8")
    for row in rows:
        assert row["tgt"] not in manifest_text
        assert row["src"] not in manifest_text

    # SHA256SUMS sidecar verifies every listed file; DONE carries the manifest sha
    sums = (out / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    names = sorted(line.split("  ", 1)[1] for line in sums)
    assert names == sorted([s["path"] for s in manifest["shards"]] + ["manifest.json"])
    for line in sums:
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    manifest_sha = hashlib.sha256((out / "manifest.json").read_bytes()).hexdigest()
    assert (out / "DONE").read_text(encoding="utf-8") == f"ok {manifest_sha}\n"


def test_mine_dump_skips_requested_suffix(tmp_path: Path) -> None:
    sentence = _dense_sentence(seed=6)
    pages = [
        {"title": "בראשית א/טעמים", "ns": 0, "text": sentence},
        {"title": "בראשית א/ניקוד", "ns": 0, "text": sentence},
    ]
    dump = _write_dump(tmp_path / "dump.xml.bz2", pages)
    out = tmp_path / "out"
    manifest = M.mine_dump(
        dump,
        [],
        [],
        {"rows": 0},
        {"docs": 0},
        out,
        skip_suffixes=frozenset({"טעמים"}),
    )
    assert manifest["counts"]["suffix_skipped"] == 1
    assert manifest["counts"]["kept"] == 1
    row = json.loads((out / manifest["shards"][0]["path"]).read_text().splitlines()[0])
    assert row["title"].endswith("/ניקוד")


def test_probe_sweep_end_to_end(tmp_path: Path) -> None:
    sentence = _dense_sentence(seed=1)
    sparse = " ".join([LETTERS[0] + QAMATS] * 8 + [LETTERS[1]] * 12) + "."
    pages = [
        {"title": "בראשית א/ניקוד", "ns": 0, "text": sentence},
        {"title": "פזמון", "ns": 0, "text": sparse},
    ]
    dump = _write_dump(tmp_path / "dump.xml.bz2", pages)
    out = tmp_path / "probe"
    report = M.probe_sweep(
        dump,
        [],
        [],
        [],
        out,
        sample_rows=5,
    )
    assert report["pages"]["ns0_pages"] == 2
    assert report["canonical"]["kept"] == 1
    sweep = report["sweep"]
    assert sweep["min_letters=20,voc_frac=0.55"]["raw"] == 1
    assert sweep["min_letters=20,voc_frac=0.55"]["unique"] == 1
    assert sweep["min_letters=8,voc_frac=0.3"]["raw"] == 2
    assert sweep["min_letters=20,voc_frac=0.3"]["raw"] == 2
    assert "min_letters=40,voc_frac=0.85" in sweep
    assert (out / "probe.json").exists() and (out / "PROBE_DONE").exists()
    sample_lines = (out / "sample.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(sample_lines) == 1
    assert report["sample"]["rows"] == 1
    assert (
        hashlib.sha256((out / "sample.jsonl").read_bytes()).hexdigest()
        == (report["sample"]["sha256"])
    )


def test_probe_sweep_counts_contamination(tmp_path: Path) -> None:
    sentence = _dense_sentence(seed=8)
    dump = _write_dump(
        tmp_path / "dump.xml.bz2",
        [{"title": "עמוד", "ns": 0, "text": sentence}],
    )
    out = tmp_path / "probe"
    report = M.probe_sweep(
        dump,
        [M.strip_marks(sentence)],
        [sentence],
        [],
        out,
        sample_rows=2,
    )
    canon = report["canonical"]
    assert canon["raw"] == 1
    assert canon["contam_exact"] == 1
    assert canon["kept"] == 0


def test_probe_sample_is_deterministic_reservoir(tmp_path: Path) -> None:
    sentences = " ".join(_dense_sentence(seed=s) for s in range(12))
    dump = _write_dump(
        tmp_path / "dump.xml.bz2",
        [{"title": "עמוד", "ns": 0, "text": sentences}],
    )
    shas = []
    for name in ("a", "b"):
        out = tmp_path / name
        report = M.probe_sweep(dump, [], [], [], out, sample_rows=5)
        assert report["canonical"]["kept"] == 12
        assert report["sample"]["rows"] == 5
        shas.append(report["sample"]["sha256"])
    assert shas[0] == shas[1]
