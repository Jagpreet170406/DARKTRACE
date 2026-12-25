
"""Tests for the DARKTRACE Registry tool runner."""

import io
import subprocess
from pathlib import Path

import pytest

from app.services.registry import runner
from app.services.registry.runner import (
    RegistryToolError,
    RegistryToolRunner,
)


@pytest.fixture
def registry_environment(tmp_path, monkeypatch):
    """Create an isolated fake Registry tool environment."""

    data_root = tmp_path / "data"
    data_root.mkdir()

    monkeypatch.setattr(runner, "DATA_ROOT", data_root)

    tool_root = tmp_path / "tools"
    batch_root = tool_root / "BatchExamples"
    batch_root.mkdir(parents=True)

    recmd_dll = tool_root / "RECmd.dll"
    sbecmd_dll = tool_root / "SBECmd.dll"

    recmd_dll.touch()
    sbecmd_dll.touch()

    (batch_root / "DFIRBatch.reb").touch()

    hive_directory = data_root / "hives"
    hive_directory.mkdir()

    output_directory = data_root / "registry_output"

    tool_runner = RegistryToolRunner(
        dotnet_path="dotnet",
        recmd_dll=recmd_dll,
        sbecmd_dll=sbecmd_dll,
        batch_root=batch_root,
    )

    return {
        "data_root": data_root,
        "hive_directory": hive_directory,
        "output_directory": output_directory,
        "batch_root": batch_root,
        "tool_runner": tool_runner,
    }


class FakeProcess:
    """Minimal Popen-compatible process for runner tests."""

    def __init__(
        self,
        command,
        *,
        returncode=0,
        stdout=b"Analysis completed",
        stderr=b"",
        timeout=False,
    ):
        self.command = command
        self.returncode = returncode
        self.stdout = io.BytesIO(stdout)
        self.stderr = io.BytesIO(stderr)
        self.timeout = timeout
        self.killed = False
        self.wait_calls = 0

    def wait(self, timeout=None):
        self.wait_calls += 1

        if self.timeout and not self.killed:
            raise subprocess.TimeoutExpired(
                cmd=self.command,
                timeout=timeout,
            )

        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9


def install_fake_process(
    monkeypatch,
    *,
    returncode=0,
    stdout=b"Analysis completed",
    stderr=b"",
    timeout=False,
    captured=None,
):
    """Install a fake Popen implementation."""

    def fake_popen(command, **kwargs):
        process = FakeProcess(
            command,
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
            timeout=timeout,
        )

        if captured is not None:
            captured["command"] = command
            captured["kwargs"] = kwargs
            captured["process"] = process

        return process

    monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)


def test_recmd_executes_with_expected_arguments(
    registry_environment,
    monkeypatch,
):
    env = registry_environment
    captured = {}

    install_fake_process(monkeypatch, captured=captured)

    result = env["tool_runner"].run_recmd(
        env["hive_directory"],
        env["output_directory"],
        "DFIRBatch.reb",
    )

    command = captured["command"]

    assert command[0] == "dotnet"
    assert command[1].endswith("RECmd.dll")
    assert "-d" in command
    assert str(env["hive_directory"]) in command
    assert "--bn" in command

    batch_argument = command[command.index("--bn") + 1]
    assert Path(batch_argument).name == "DFIRBatch.reb"

    assert "--csv" in command
    assert str(env["output_directory"]) in command
    assert "--nl" in command

    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["stdout"] == subprocess.PIPE
    assert captured["kwargs"]["stderr"] == subprocess.PIPE
    assert result.success is True
    assert result.tool == "RECmd"
    assert result.return_code == 0
    assert result.stdout == "Analysis completed"


def test_sbecmd_executes_with_expected_arguments(
    registry_environment,
    monkeypatch,
):
    env = registry_environment
    captured = {}

    install_fake_process(monkeypatch, captured=captured)

    result = env["tool_runner"].run_sbecmd(
        env["hive_directory"],
        env["output_directory"],
    )

    command = captured["command"]

    assert command[0] == "dotnet"
    assert command[1].endswith("SBECmd.dll")
    assert "-d" in command
    assert str(env["hive_directory"]) in command
    assert "--csv" in command
    assert str(env["output_directory"]) in command
    assert "--nl" in command

    assert captured["kwargs"]["shell"] is False
    assert result.success is True
    assert result.tool == "SBECmd"
    assert result.return_code == 0


def test_rejects_hive_directory_outside_data_root(
    registry_environment,
):
    env = registry_environment
    outside_directory = env["data_root"].parent / "outside"
    outside_directory.mkdir()

    with pytest.raises(RegistryToolError):
        env["tool_runner"].run_recmd(
            outside_directory,
            env["output_directory"],
            "DFIRBatch.reb",
        )


def test_rejects_output_directory_outside_data_root(
    registry_environment,
):
    env = registry_environment
    outside_directory = env["data_root"].parent / "outside_output"

    with pytest.raises(RegistryToolError):
        env["tool_runner"].run_sbecmd(
            env["hive_directory"],
            outside_directory,
        )


@pytest.mark.parametrize(
    "batch_file",
    [
        "",
        "../DFIRBatch.reb",
        "..\\DFIRBatch.reb",
        "invalid.txt",
        "missing.reb",
    ],
)
def test_rejects_invalid_batch_files(
    registry_environment,
    batch_file,
):
    env = registry_environment

    with pytest.raises(RegistryToolError):
        env["tool_runner"].run_recmd(
            env["hive_directory"],
            env["output_directory"],
            batch_file,
        )


@pytest.mark.parametrize(
    "timeout",
    [
        0,
        -1,
        1801,
        True,
        1.5,
        "300",
    ],
)
def test_rejects_invalid_timeouts(
    registry_environment,
    timeout,
):
    env = registry_environment

    with pytest.raises(RegistryToolError):
        env["tool_runner"].run_sbecmd(
            env["hive_directory"],
            env["output_directory"],
            timeout_seconds=timeout,
        )


def test_raises_error_when_tool_returns_nonzero_exit_code(
    registry_environment,
    monkeypatch,
):
    env = registry_environment

    install_fake_process(
        monkeypatch,
        returncode=1,
        stdout=b"",
        stderr=b"Registry hive processing failed",
    )

    with pytest.raises(
        RegistryToolError,
        match="exited with code 1",
    ):
        env["tool_runner"].run_sbecmd(
            env["hive_directory"],
            env["output_directory"],
        )


def test_raises_error_when_tool_times_out(
    registry_environment,
    monkeypatch,
):
    env = registry_environment
    captured = {}

    install_fake_process(
        monkeypatch,
        timeout=True,
        captured=captured,
    )

    with pytest.raises(
        RegistryToolError,
        match="timeout",
    ):
        env["tool_runner"].run_sbecmd(
            env["hive_directory"],
            env["output_directory"],
        )

    assert captured["process"].killed is True


def test_rejects_missing_recmd_binary(
    registry_environment,
):
    env = registry_environment

    env["tool_runner"].recmd_dll = (
        env["data_root"] / "missing.dll"
    )

    with pytest.raises(
        RegistryToolError,
        match="RECmd DLL is not available",
    ):
        env["tool_runner"].run_recmd(
            env["hive_directory"],
            env["output_directory"],
            "DFIRBatch.reb",
        )


def test_rejects_missing_sbecmd_binary(
    registry_environment,
):
    env = registry_environment

    env["tool_runner"].sbecmd_dll = (
        env["data_root"] / "missing.dll"
    )

    with pytest.raises(
        RegistryToolError,
        match="SBECmd DLL is not available",
    ):
        env["tool_runner"].run_sbecmd(
            env["hive_directory"],
            env["output_directory"],
        )


def test_rejects_nonexistent_hive_directory(
    registry_environment,
):
    env = registry_environment
    missing_directory = env["data_root"] / "missing_hives"

    with pytest.raises(RegistryToolError):
        env["tool_runner"].run_sbecmd(
            missing_directory,
            env["output_directory"],
        )


def test_creates_output_directory(
    registry_environment,
    monkeypatch,
):
    env = registry_environment

    install_fake_process(monkeypatch)

    result = env["tool_runner"].run_sbecmd(
        env["hive_directory"],
        env["output_directory"],
    )

    assert env["output_directory"].is_dir()
    assert result.success is True


def test_rejects_batch_file_with_wrong_extension(
    registry_environment,
):
    env = registry_environment

    with pytest.raises(
        RegistryToolError,
        match="\\.reb",
    ):
        env["tool_runner"].run_recmd(
            env["hive_directory"],
            env["output_directory"],
            "DFIRBatch.txt",
        )


def test_stdout_capture_is_bounded(
    registry_environment,
    monkeypatch,
):
    env = registry_environment
    oversized_output = b"A" * (
        runner.MAX_CAPTURED_OUTPUT_BYTES + 100
    )

    install_fake_process(
        monkeypatch,
        stdout=oversized_output,
    )

    result = env["tool_runner"].run_sbecmd(
        env["hive_directory"],
        env["output_directory"],
    )

    assert len(result.stdout.encode("utf-8")) == (
        runner.MAX_CAPTURED_OUTPUT_BYTES
    )


def test_stderr_capture_is_bounded(
    registry_environment,
    monkeypatch,
):
    env = registry_environment
    oversized_output = b"B" * (
        runner.MAX_CAPTURED_OUTPUT_BYTES + 100
    )

    install_fake_process(
        monkeypatch,
        stderr=oversized_output,
    )

    result = env["tool_runner"].run_sbecmd(
        env["hive_directory"],
        env["output_directory"],
    )

    assert len(result.stderr.encode("utf-8")) == (
        runner.MAX_CAPTURED_OUTPUT_BYTES
    )
