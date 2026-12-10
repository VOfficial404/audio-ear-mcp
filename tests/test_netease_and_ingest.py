"""Tests for NetEase share text parsing, SSRF guards, and local path/library rules."""

from __future__ import annotations

from pathlib import Path
import pytest

from audio_ear_mcp.config import Settings
from audio_ear_mcp.ingest.local import find_in_personal_library, resolve_local_audio_path
from audio_ear_mcp.ingest.netease import extract_netease_url, extract_song_id_from_url
from audio_ear_mcp.ingest.router import validate_public_url


def test_extract_netease_url_from_share_text() -> None:
    share = (
        "分享ファル公/篠崎あやと/大瀬良あい的单曲"
        "《わらわを俗世へ連れてって！ (带本姑娘去凡尘吧！)》"
        "https://163cn.tv/bmULqH3j (@网易云音乐)"
    )
    assert extract_netease_url(share) == "https://163cn.tv/bmULqH3j"
    assert extract_song_id_from_url("https://music.163.com/#/song?id=186016&uct2=abc") == "186016"
    assert extract_song_id_from_url("https://y.music.163.com/m/song?id=26123456") == "26123456"


def test_ssrf_blocks_loopback_and_private_ips() -> None:
    s = Settings(block_private_urls=True)
    for bad in (
        "http://127.0.0.1:9881/audio.wav",
        "http://localhost/secret.mp3",
        "http://169.254.169.254/latest/meta-data",
        "http://192.168.1.10/song.flac",
        "http://198.18.0.215/literal.mp3",
        "ftp://example.com/a.mp3",
    ):
        with pytest.raises((PermissionError, ValueError)):
            validate_public_url(bad, s)


def test_ssrf_allows_public_domain_via_fake_ip_tun_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    s = Settings(block_private_urls=True)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("198.18.0.215", 443))],
    )
    validate_public_url("https://www.bilibili.com/video/BV1aUnb6RE97/", s)


def test_allowed_media_dirs_enforced(tmp_path: Path) -> None:
    allowed_dir = tmp_path / "allowed"
    blocked_dir = tmp_path / "blocked"
    allowed_dir.mkdir()
    blocked_dir.mkdir()

    ok_file = allowed_dir / "ok.wav"
    no_file = blocked_dir / "secret.wav"
    ok_file.write_bytes(b"RIFF")
    no_file.write_bytes(b"RIFF")

    s = Settings(allowed_media_dirs=str(allowed_dir))
    assert resolve_local_audio_path(str(ok_file), s) == ok_file.resolve()
    with pytest.raises(PermissionError):
        resolve_local_audio_path(str(no_file), s)


def test_personal_music_library_prefers_lossless(tmp_path: Path) -> None:
    lib = tmp_path / "Music" / "ArtistA"
    lib.mkdir(parents=True)
    mp3 = lib / "Night Drive.mp3"
    flac = lib / "Night Drive.flac"
    mp3.write_bytes(b"a")
    flac.write_bytes(b"b")

    s = Settings(music_library_dirs=str(tmp_path / "Music"))
    hit = find_in_personal_library("Night Drive", "ArtistA", s)
    assert hit == flac
