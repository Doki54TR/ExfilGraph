"""Faz 3 şablonu, sonuç iskeleti ve 2 saatlik havuz listesi: ölçülmemiş değer sızmamalı, biçim bozulmamalı."""
import copy
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "scripts"))
import faz3_dogrula_semalar as sema  # noqa: E402


@pytest.fixture(scope="module")
def reference():
    return sema.read_json(sema.REFERENCE)


@pytest.fixture(scope="module")
def manifest():
    return sema.read_json(sema.MANIFEST)


@pytest.fixture
def skeleton():
    return sema.read_json(sema.SKELETON)


@pytest.fixture(scope="module")
def template():
    """Rapor ileride doldurulsa da şablon kuralları sınanabilsin diye bekleyen hali yeniden kurulur."""
    out, name = [], ""
    for line in sema.REPORT.read_text(encoding="utf-8").splitlines():
        if line.startswith("## ") or line.startswith("### "):
            name, row = line.lstrip("# "), 0
        if line.startswith("|") and name in sema.TABLES:
            row += 1
            if row > 2:
                cells = line.strip("|").split("|")
                fixed = sema.TABLES[name]
                line = "|" + "|".join(cells[:fixed] + [f" {sema.PENDING} "] * (len(cells) - fixed)) + "|"
        out.append(line)
    text = "\n".join(out)
    if f"**Durum: {sema.PENDING}.**" not in text:
        pytest.skip("rapor doldurulmuş; bekleyen şablon kuralları artık geçerli değil")
    return text


def test_current_files_are_valid(reference, manifest, skeleton):
    has_results = any((ROOT / "reports/faz3").glob("*/sonuclar.json"))
    assert sema.check_report(sema.REPORT.read_text(encoding="utf-8"), has_results) == []
    assert sema.check_skeleton(skeleton, reference, manifest) == []


def test_skeleton_with_a_number_is_rejected(reference, manifest, skeleton):
    skeleton["sonuclar"]["xgb/pair"]["test"]["recall"] = 0.5
    assert any("ölçülmemiş değer" in e for e in sema.check_skeleton(skeleton, reference, manifest))


def test_missing_and_extra_fields_are_rejected(reference, manifest, skeleton):
    broken = copy.deepcopy(skeleton)
    del broken["sonuclar"]["gnn/session"]["tohumlar"]
    broken["yeni"] = None
    errors = sema.check_skeleton(broken, reference, manifest)
    assert any("eksik alan" in e and "tohumlar" in e for e in errors) and any("fazla alan: yeni" in e for e in errors)


def test_a_malformed_single_event_is_rejected(reference, manifest, skeleton):
    del skeleton["sonuclar"]["xgb/pair"]["test"]["olaylar"]["v2_test_24/exfil_doh"]["yakalanan"]
    assert sema.check_skeleton(skeleton, reference, manifest)


def test_events_must_match_the_plan(reference, manifest, skeleton):
    events = skeleton["sonuclar"]["xgb/pair"]["test"]["olaylar"]
    assert len(events) == 72 and len(skeleton["sonuclar"]["xgb/pair"]["val"]["olaylar"]) == 12
    events.pop("v2_test_07/exfil_doh")
    assert any("olay listesi" in e for e in sema.check_skeleton(skeleton, reference, manifest))


def test_real_phase2_result_passes_the_same_check(reference):
    assert sema.check_result(reference, reference, sema.read_json(ROOT / "configs/havuz.json")) == []


def test_filled_cell_in_pending_report_is_rejected(template):
    assert sema.check_report(template, False) == []
    row = "| XGBoost `pair` | " + sema.PENDING
    assert row in template
    assert any("hücre dolu" in e for e in sema.check_report(template.replace(row, "| XGBoost `pair` | 0,99"), False))


def test_filled_report_needs_a_real_result_file(template):
    filled = template.replace(f"**Durum: {sema.PENDING}.**", "**Durum: TAMAM.**")
    assert any("sonuclar.json yok" in e for e in sema.check_report(filled, False))
    assert sema.check_report(filled, True) == []


def test_missing_section_is_rejected(template):
    assert "eksik bölüm: 6. Sınırlar" in sema.check_report(template.replace("## 6. Sınırlar", "## Son"), False)


def test_two_hour_pool_differs_only_in_duration(manifest):
    full = json.loads((ROOT / "configs/havuz_v2.json").read_text(encoding="utf-8"))
    assert manifest["kosular"] == full["kosular"] and manifest["ad"] != full["ad"]
    assert (manifest["senaryo"], manifest["yavaslik"]) == (full["senaryo"], full["yavaslik"])
    assert manifest["sure_s"] == 7200 and manifest["onerilen_paralel"] == 2
    assert Counter(r["bolme"] for r in manifest["kosular"]) == {"train": 6, "val": 4, "test": 24}
    assert any("/var/tmp/exfilgraph" in note for note in manifest["notlar"])
