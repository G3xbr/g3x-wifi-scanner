from __future__ import annotations

import numpy as np

from g3x_wifi_scanner.sources import parse_netsh_text, parse_serial_line


def test_parse_csi_jsonl() -> None:
    sample = parse_serial_line(
        'CSI:{"type":"csi","seq":7,"rssi":-44.5,"channel":6,'
        '"noise_floor":-93,"amplitude":[1,2,3,4,5,6]}'
    )
    assert sample is not None
    assert sample.source == "esp32"
    assert sample.sequence == 7
    assert sample.channel == 6
    assert sample.rssi == -44.5
    np.testing.assert_array_equal(sample.amplitudes, [1, 2, 3, 4, 5, 6])


def test_parse_ignores_logs_and_bad_frames() -> None:
    assert parse_serial_line("booting...") is None
    assert parse_serial_line("{bad-json}") is None
    assert parse_serial_line('{"type":"status","amplitude":[1,2,3,4]}') is None
    assert parse_serial_line('{"type":"csi","amplitude":[1,2,3]}') is None


def test_netsh_channel_is_not_overwritten_by_utilization() -> None:
    text = """
SSID 1 : MyWifi2G
    BSSID 1 : aa:bb:cc:dd:ee:ff
         Sinal : 100%
         Banda : 2,4 GHz
         Canal : 1
             Utilização do canal: 71 (27 %)
"""
    result = parse_netsh_text(text, ("MyWifi2G",))
    assert result["MyWifi2G"][0]["channel"] == 1
    assert result["MyWifi2G"][0]["signal_percent"] == 100
