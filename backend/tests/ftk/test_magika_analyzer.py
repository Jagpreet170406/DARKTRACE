
import io
from types import SimpleNamespace

import pytest

import app.services.magika.analyzer as analyzer


def fake_magika_result():
    output = SimpleNamespace(
        description="Synthetic text file",
        label="txt",
        mime_type="text/plain",
        group="text",
        extensions=["txt"],
    )

    return SimpleNamespace(
        ok=True,
        output=output,
        score=0.99,
    )


def test_successful_analysis_deletes_temporary_file(monkeypatch, tmp_path):
    captured_paths = []

    def fake_identify_path(path):
        captured_paths.append(path)
        return fake_magika_result()

    monkeypatch.setattr(
        analyzer._magika,
        "identify_path",
        fake_identify_path,
    )
    monkeypatch.setattr(
        analyzer.tempfile,
        "tempdir",
        str(tmp_path),
    )

    result = analyzer.analyse_file(
        file_stream=io.BytesIO(b"Synthetic test content"),
        filename="sample.txt",
        max_bytes=1024,
    )

    assert result["status"] == "success"
    assert result["extension_matches"] is True

    assert len(captured_paths) == 1
    assert not analyzer.os.path.exists(captured_paths[0])

    assert list(tmp_path.iterdir()) == []


def test_analysis_exception_deletes_temporary_file(monkeypatch, tmp_path):
    captured_paths = []

    def fake_identify_path(path):
        captured_paths.append(path)
        raise RuntimeError("Synthetic Magika failure")

    monkeypatch.setattr(
        analyzer._magika,
        "identify_path",
        fake_identify_path,
    )
    monkeypatch.setattr(
        analyzer.tempfile,
        "tempdir",
        str(tmp_path),
    )

    with pytest.raises(RuntimeError):
        analyzer.analyse_file(
            file_stream=io.BytesIO(b"Synthetic test content"),
            filename="sample.txt",
            max_bytes=1024,
        )

    assert len(captured_paths) == 1
    assert not analyzer.os.path.exists(captured_paths[0])

    assert list(tmp_path.iterdir()) == []


def test_oversized_file_deletes_partial_temporary_file(monkeypatch, tmp_path):
    monkeypatch.setattr(
        analyzer.tempfile,
        "tempdir",
        str(tmp_path),
    )

    with pytest.raises(ValueError, match="maximum upload size"):
        analyzer.analyse_file(
            file_stream=io.BytesIO(b"A" * 20),
            filename="large.txt",
            max_bytes=10,
        )

    assert list(tmp_path.iterdir()) == []
