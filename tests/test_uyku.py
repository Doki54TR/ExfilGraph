"""Uyku ve duvar saati denetimi: uyuyan, sapan ya da kanıtlanamayan koşu tamam sayılmaz."""
import json
import stat
from types import SimpleNamespace

import havuz_uret
import pytest
import uyku
from uyku import Clock, SleepError, check_duration, check_sleep

HOUR = 3600.0


def test_clean_run_passes_and_reports_deviation():
    result = check_sleep(Clock(1000.0, 50.0), Clock(1000 + HOUR + 0.4, 50 + HOUR), [])
    assert result["duvar_saati_sapmasi_s"] == 0.4 and result["uyku_kaydi"] == 0 and result["surum"] == 2


@pytest.mark.parametrize("event", uyku.SLEEP_EVENTS)
def test_any_sleep_event_rejects_even_without_deviation(event):
    with pytest.raises(SleepError, match=str(event)):
        check_sleep(Clock(1000.0, 50.0), Clock(1000 + HOUR, 50 + HOUR), [{"id": event, "zaman": 2000.0}])


@pytest.mark.parametrize("frozen_s, ok", [(78, False), (15.5, False), (-15.5, False), (14.5, True)])
def test_frozen_vm_clock_is_rejected(frozen_s, ok):
    """78 sn: Faz 2'de olay kaydından bağımsız ölçülen gerçek donma."""
    begin, end = Clock(1000.0, 50.0), Clock(1000 + HOUR + frozen_s, 50 + HOUR)
    if ok:
        check_sleep(begin, end, [])
    else:
        with pytest.raises(SleepError, match="sapmış"):
            check_sleep(begin, end, [])


def test_capture_shorter_or_longer_than_plan_is_rejected():
    assert check_duration(3598.5, 3600) == -1.5
    for captured in (3584.0, 3616.0):
        with pytest.raises(SleepError, match="plan"):
            check_duration(captured, 3600)


@pytest.fixture
def fake_powershell(tmp_path, monkeypatch):
    def install(body):
        script = tmp_path / "powershell"
        script.write_text(f"#!/bin/sh\n{body}\n")
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setattr(uyku, "POWERSHELL", str(script))
    return install


def test_event_output_is_parsed(fake_powershell):
    fake_powershell(r"printf 'OLAY 507 2000500\r\nOLAY 506 1000500\r\nBITTI 2\r\n'")
    assert sleep_ids() == [506, 507]
    fake_powershell(r"printf 'BITTI 0\r\n'")
    assert sleep_ids() == []


def sleep_ids():
    return [e["id"] for e in uyku.sleep_events(1000, 2001)]


@pytest.mark.parametrize("body", ["exit 3", "echo beklenmeyen; exit 0", r"printf 'OLAY 506 1000500\r\nBITTI 2\r\n'", "true"])
def test_unreadable_event_log_rejects_the_run(fake_powershell, body):
    fake_powershell(body)
    with pytest.raises(SleepError):
        sleep_ids()


@pytest.fixture
def pool(tmp_path, monkeypatch):
    """Laboratuvarı ve paket denetimini sahte çıktıyla değiştirir; geri kalan üretim yolu gerçektir."""
    monkeypatch.setattr(havuz_uret, "WORK", tmp_path / "is")
    manifest = tmp_path / "liste.json"
    manifest.write_text(json.dumps({"ad": "deneme", "senaryo": "v2", "sure_s": 3600, "yavaslik": 15, "kosular": [
        {"ad": "k1", "tohum": 1, "bolme": "duman", "sizinti": True}]}))
    pool = havuz_uret.Pool(manifest)
    pool.out = tmp_path / "havuz"
    state = SimpleNamespace(pool=pool, wall=3610.0, captured=3599.0, events=[])
    calls = iter(())

    def run(cmd, **_):
        if cmd[0] == "bash":
            data = havuz_uret.Path(cmd[-1])
            data.mkdir()
            (data / "trafik.pcap.gz").write_bytes(b"x")
        else:
            data = havuz_uret.Path(cmd[-1])
            (data / "ozet.json").write_text(json.dumps({
                "paket": 1, "oturum": 1, "graflar": {}, "sure_s": state.captured, "pcap_gz_bayt": 1,
                "pcap_gz_sha256": havuz_uret.digest(b"x")}))

    def clock():
        nonlocal calls
        value = next(calls, None)
        if value is None:
            calls = iter([Clock(1000 + state.wall, 3610.0)])
            value = Clock(1000.0, 0.0)
        return value
    monkeypatch.setattr(havuz_uret.subprocess, "run", run)
    monkeypatch.setattr(uyku, "read_clock", clock)
    monkeypatch.setattr(uyku, "sleep_events", lambda a, b: state.events)
    return state


def test_work_dir_is_outside_onedrive():
    """Proje OneDrive altında; geçici dosyalar ne projede ne de bir Windows diskinde olmalı."""
    work = havuz_uret.WORK.resolve()
    assert work.is_absolute() and not work.is_relative_to(havuz_uret.ROOT) and not work.is_relative_to("/mnt")


def test_clean_run_enters_pool_with_audit_record(pool):
    run = pool.pool.runs[0]
    pool.pool.produce(run)
    assert not list(havuz_uret.WORK.glob("*/*"))  # başarılı koşunun geçici klasörü silinir
    assert pool.pool.finished(run)["uyku_denetimi"]["uyku_kaydi"] == 0


@pytest.mark.parametrize("change", [{"wall": 3610.0 + 78}, {"captured": 3500.0}, {"events": [{"id": 506, "zaman": 1500.0}]}])
def test_bad_run_never_enters_pool(pool, change):
    vars(pool).update(change)
    run = pool.pool.runs[0]
    with pytest.raises(SleepError):
        pool.pool.produce(run)
    assert pool.pool.finished(run) is None and not list(pool.pool.out.glob("k1*"))


def test_v2_run_without_audit_is_not_finished(pool):
    run = pool.pool.runs[0]
    pool.pool.produce(run)
    path = pool.pool.out / "k1/ozet.json"
    summary = json.loads(path.read_text())
    del summary["uyku_denetimi"]
    path.write_text(json.dumps(summary))
    with pytest.raises(SystemExit, match="uyku denetimi"):
        pool.pool.finished(run)
