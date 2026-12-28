import pytest
from exfilgraph.labels import UnknownLabelError, load_mapping, normalize


def test_mapping_matches_schema():
    assert set(load_mapping()["seviye1"]) == {"RECON", "INTRUSION", "C2", "EXFIL", "DOS"}


@pytest.mark.parametrize("dataset,raw,level1,target", [
    ("ufu_doh_exf", "Exfiltration", ("EXFIL",), 1),
    ("ctu13", "flow=From-Botnet-V52-1-ICMP", ("DOS",), 0),
    ("ctu13", "flow=From-Botnet-V52-1-TCP-CC106-IRC-Not-Encrypted", ("C2",), 0),
    ("ctu13", "flow=To-Background-UDP-CVUT-DNS-Server", ("UNLABELED",), None),
    ("ctu13", "flow=Normal-V52-HTTP-windowsupdate", ("BENIGN",), 0),
    ("bot_iot", "Theft/Data_Exfiltration", ("EXFIL",), 1),
    ("bot_iot", "Theft/Keylogging", ("EXFIL", "INTRUSION"), None),
    ("bot_iot", "DDoS/TCP", ("DOS",), 0),
    ("cicids2017", "Infiltration", ("INTRUSION",), 0),
    ("cira_cic_dohbrw2020", "Malicious", ("C2", "EXFIL"), None),
    ("unsw_nb15", "", ("BENIGN",), 0),
])
def test_normalize(dataset, raw, level1, target):
    label = normalize(dataset, raw)
    assert (label.level1, label.target) == (level1, target)


def test_unknown_label_is_not_silently_benign():
    with pytest.raises(UnknownLabelError):
        normalize("cicids2017", "YeniSaldiri")


def test_positive_target_always_means_pure_exfil():
    for name, ds in load_mapping()["veri_setleri"].items():
        for rule in ds["kurallar"]:
            assert (rule["hedef"] == 1) <= (rule["seviye1"] == ["EXFIL"]), name
            if rule["seviye1"] in (["UNLABELED"], ["GENERIC_MALICIOUS"]):
                assert rule["hedef"] is None, name
