
"""Safe execution wrapper for RECmd and SBECmd."""

from __future__ import annotations

import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path


DATA_ROOT = Path("/app/data").resolve()

RECMD_DLL = Path(
    "/opt/darktrace/tools/RECmd/RECmd-net10/RECmd/RECmd.dll"
)

SBECMD_DLL = Path(
    "/opt/darktrace/tools/RECmd/SBECmd/SBECmd.dll"
)

RECMD_BATCH_ROOT = Path(
    "/opt/darktrace/tools/RECmd/RECmd-net10/RECmd/BatchExamples"
)

DEFAULT_TIMEOUT_SECONDS = 300
MAX_TIMEOUT_SECONDS = 1800

MAX_CAPTURED_OUTPUT_BYTES = 1024 * 1024
OUTPUT_READ_CHUNK_BYTES = 64 * 1024


class RegistryToolError(RuntimeError):
    """Raised when Registry tool execution fails validation or execution."""


@dataclass(frozen=True)
class RegistryToolResult:
    """Result returned after executing a Registry analysis tool."""

    tool: str
    success: bool
    return_code: int
    stdout: str
    stderr: str
    output_directory: str
    elapsed_seconds: float


def _validate_data_directory(
    directory: str | Path,
    *,
    must_exist: bool,
) -> Path:
    """Resolve a directory and ensure it stays inside DARKTRACE data storage."""

    try:
        resolved = Path(directory).resolve(strict=must_exist)
        resolved.relative_to(DATA_ROOT)
    except (OSError, ValueError, TypeError) as exc:
        raise RegistryToolError(
            "Directory must be inside the DARKTRACE data directory."
        ) from exc

    if must_exist:
        if not resolved.is_dir():
            raise RegistryToolError("Input path must be a directory.")
    else:
        resolved.mkdir(parents=True, exist_ok=True)

        if not resolved.is_dir():
            raise RegistryToolError("Output path must be a directory.")

    return resolved


def _validate_timeout(timeout_seconds: int) -> int:
    if isinstance(timeout_seconds, bool) or not isinstance(
        timeout_seconds, int
    ):
        raise RegistryToolError("Timeout must be an integer.")

    if not 1 <= timeout_seconds <= MAX_TIMEOUT_SECONDS:
        raise RegistryToolError(
            f"Timeout must be between 1 and {MAX_TIMEOUT_SECONDS} seconds."
        )

    return timeout_seconds


def _drain_stream(stream, captured: bytearray) -> None:
    """Drain a subprocess stream while retaining only bounded output."""

    try:
        while True:
            chunk = stream.read(OUTPUT_READ_CHUNK_BYTES)

            if not chunk:
                break

            remaining = MAX_CAPTURED_OUTPUT_BYTES - len(captured)

            if remaining > 0:
                captured.extend(chunk[:remaining])
    finally:
        stream.close()


def _run_command(
    *,
    tool: str,
    command: list[str],
    output_directory: Path,
    timeout_seconds: int,
) -> RegistryToolResult:
    """Execute a tool without a shell and with bounded output capture."""

    started = time.monotonic()
    stdout_capture = bytearray()
    stderr_capture = bytearray()

    try:
        process = subprocess.Popen(
            command,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(DATA_ROOT),
        )
    except OSError as exc:
        raise RegistryToolError(
            f"Unable to start {tool}: {exc}"
        ) from exc

    stdout_thread = threading.Thread(
        target=_drain_stream,
        args=(process.stdout, stdout_capture),
        daemon=True,
    )
    stderr_thread = threading.Thread(
        target=_drain_stream,
        args=(process.stderr, stderr_capture),
        daemon=True,
    )

    stdout_thread.start()
    stderr_thread.start()

    try:
        return_code = process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()

        stdout_thread.join()
        stderr_thread.join()

        elapsed = time.monotonic() - started

        raise RegistryToolError(
            f"{tool} exceeded its {timeout_seconds}-second timeout "
            f"after {elapsed:.1f} seconds."
        ) from exc

    stdout_thread.join()
    stderr_thread.join()

    elapsed = time.monotonic() - started

    stdout = stdout_capture.decode("utf-8", errors="replace")
    stderr = stderr_capture.decode("utf-8", errors="replace")

    result = RegistryToolResult(
        tool=tool,
        success=return_code == 0,
        return_code=return_code,
        stdout=stdout,
        stderr=stderr,
        output_directory=str(output_directory),
        elapsed_seconds=round(elapsed, 3),
    )

    if not result.success:
        raise RegistryToolError(
            f"{tool} exited with code {result.return_code}. "
            f"Error output: {result.stderr[-2000:]}"
        )

    return result


def _resolve_tool_file(
    path: Path,
    *,
    description: str,
    allowed_root: Path | None = None,
) -> Path:
    """Validate a tool file and reject missing files and symlinks."""

    try:
        if path.is_symlink():
            raise RegistryToolError(f"{description} is not available.")

        resolved = path.resolve(strict=True)

        if not resolved.is_file():
            raise RegistryToolError(f"{description} is not available.")

        if allowed_root is not None:
            resolved_root = allowed_root.resolve(strict=True)
            resolved.relative_to(resolved_root)

        return resolved

    except RegistryToolError:
        raise
    except (OSError, ValueError) as exc:
        raise RegistryToolError(
            f"{description} is not available."
        ) from exc


class RegistryToolRunner:
    """Run RECmd and SBECmd against extracted registry hives."""

    def __init__(
        self,
        dotnet_path: str = "dotnet",
        recmd_dll: Path = RECMD_DLL,
        sbecmd_dll: Path = SBECMD_DLL,
        batch_root: Path = RECMD_BATCH_ROOT,
    ) -> None:
        self.dotnet_path = dotnet_path
        self.recmd_dll = Path(recmd_dll)
        self.sbecmd_dll = Path(sbecmd_dll)
        self.batch_root = Path(batch_root)

    def run_recmd(
        self,
        hive_directory: str | Path,
        output_directory: str | Path,
        batch_file: str,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> RegistryToolResult:
        """Run RECmd using a batch file from the bundled BatchExamples."""

        timeout_seconds = _validate_timeout(timeout_seconds)

        hive_path = _validate_data_directory(
            hive_directory,
            must_exist=True,
        )
        output_path = _validate_data_directory(
            output_directory,
            must_exist=False,
        )

        if not isinstance(batch_file, str) or not batch_file.strip():
            raise RegistryToolError("A batch filename is required.")

        if Path(batch_file).name != batch_file:
            raise RegistryToolError("Invalid batch filename.")

        if not batch_file.lower().endswith(".reb"):
            raise RegistryToolError("Batch file must have a .reb extension.")

        batch_root = _resolve_tool_file(
            self.batch_root,
            description="RECmd batch directory",
        ) if self.batch_root.is_file() else self.batch_root

        try:
            batch_root = batch_root.resolve(strict=True)
            batch_path = _resolve_tool_file(
                batch_root / batch_file,
                description="Requested RECmd batch file",
                allowed_root=batch_root,
            )
        except (OSError, ValueError) as exc:
            raise RegistryToolError(
                "Requested RECmd batch file was not found."
            ) from exc

        if not batch_root.is_dir():
            raise RegistryToolError(
                "Requested RECmd batch file was not found."
            )

        recmd_dll = _resolve_tool_file(
            self.recmd_dll,
            description="RECmd DLL",
        )

        command = [
            self.dotnet_path,
            str(recmd_dll),
            "-d",
            str(hive_path),
            "--bn",
            str(batch_path),
            "--csv",
            str(output_path),
            "--nl",
        ]

        return _run_command(
            tool="RECmd",
            command=command,
            output_directory=output_path,
            timeout_seconds=timeout_seconds,
        )

    def run_sbecmd(
        self,
        hive_directory: str | Path,
        output_directory: str | Path,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> RegistryToolResult:
        """Run SBECmd to extract ShellBags data from registry hives."""

        timeout_seconds = _validate_timeout(timeout_seconds)

        hive_path = _validate_data_directory(
            hive_directory,
            must_exist=True,
        )
        output_path = _validate_data_directory(
            output_directory,
            must_exist=False,
        )

        sbecmd_dll = _resolve_tool_file(
            self.sbecmd_dll,
            description="SBECmd DLL",
        )

        command = [
            self.dotnet_path,
            str(sbecmd_dll),
            "-d",
            str(hive_path),
            "--csv",
            str(output_path),
            "--nl",
        ]

        return _run_command(
            tool="SBECmd",
            command=command,
            output_directory=output_path,
            timeout_seconds=timeout_seconds,
        )
