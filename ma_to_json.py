#!/usr/bin/env python3
"""
Parse Maya ASCII (.ma) files and export createNode mesh data to JSON.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

CREATE_NODE_MESH_RE = re.compile(r"^createNode\s+mesh\b")
CREATE_NODE_ANY_RE = re.compile(r"^createNode\s+\S")
NAME_RE = re.compile(r'(?:-n|-name)\s+"([^"]+)"')
PARENT_RE = re.compile(r'(?:-p|-parent)\s+"([^"]+)"')
SET_ATTR_RE = re.compile(r"^\s+setAttr\b")
INDENTED_LINE_RE = re.compile(r"^\s+\S")
ATTR_NAME_RE = re.compile(r'"(\.[^"]+)"')
TYPE_RE = re.compile(r'-type\s+"([^"]+)"')

REPORT_JSON_NAME = "ma_parse_report.json"
REPORT_TXT_NAME = "ma_parse_report.txt"
GENERAL_REPORT_JSON_NAME = "ma_parse_general_report.json"
GENERAL_REPORT_TXT_NAME = "ma_parse_general_report.txt"
SCRIPT_DIR = Path(__file__).resolve().parent


@dataclass
class ParseWarning:
    message: str
    reason: str
    mesh_name: str | None = None


@dataclass
class FileResult:
    file: str
    path: str
    status: str
    mesh_count: int = 0
    output: str | None = None
    warnings: list[ParseWarning] = field(default_factory=list)
    error: str | None = None
    error_reason: str | None = None


@dataclass
class ParseReport:
    generated_at: str
    input_path: str
    total_files: int
    passed: int
    failed: int
    total_meshes: int
    total_warnings: int = 0
    files: list[FileResult] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return self.failed == 0


def warning_to_dict(warning: ParseWarning) -> dict[str, str | None]:
    return {
        "mesh_name": warning.mesh_name,
        "message": warning.message,
        "reason": warning.reason,
    }


def file_result_to_dict(item: FileResult) -> dict[str, object]:
    return {
        "file": item.file,
        "path": item.path,
        "status": item.status,
        "mesh_count": item.mesh_count,
        "output": item.output,
        "warnings": [warning_to_dict(w) for w in item.warnings],
        "error": item.error,
        "error_reason": item.error_reason,
    }


def parse_setattr_command(command: str) -> tuple[str, object] | None:
    """Extract attribute name and value from a complete setAttr command string."""
    attr_match = ATTR_NAME_RE.search(command)
    if not attr_match:
        return None

    attr_name = attr_match.group(1)
    tail = command[attr_match.end() :].strip()

    type_match = TYPE_RE.search(tail)
    if type_match:
        attr_type = type_match.group(1)
        value_text = TYPE_RE.sub("", tail, count=1).strip().rstrip(";").strip()
        tokens = value_text.split()
        if attr_type in {"double3", "float3", "long3", "short3"} and len(tokens) >= 3:
            value: object = [float(tokens[0]), float(tokens[1]), float(tokens[2])]
        elif attr_type in {"double2", "float2", "long2", "short2"} and len(tokens) >= 2:
            value = [float(tokens[0]), float(tokens[1])]
        elif attr_type == "string":
            value = value_text.strip('"')
        elif attr_type == "stringArray":
            value = tokens
        else:
            value = value_text
        return attr_name, {"type": attr_type, "value": value}

    value_text = tail.rstrip(";").strip()
    if not value_text:
        value = True
    elif value_text in {"yes", "no", "on", "off"}:
        value = value_text
    else:
        tokens = value_text.split()
        if len(tokens) == 1:
            try:
                value = int(tokens[0])
            except ValueError:
                try:
                    value = float(tokens[0])
                except ValueError:
                    value = value_text
        else:
            parsed: list[float | int] = []
            for token in tokens:
                try:
                    parsed.append(int(token))
                except ValueError:
                    try:
                        parsed.append(float(token))
                    except ValueError:
                        parsed.append(token)
            value = parsed if parsed else value_text

    return attr_name, value


def parse_mesh_block(lines: list[str]) -> dict[str, object]:
    """Parse name, parent and setAttr data from a mesh node block."""
    header = lines[0]
    name_match = NAME_RE.search(header)
    parent_match = PARENT_RE.search(header)

    mesh: dict[str, object] = {
        "name": name_match.group(1) if name_match else "",
        "parent": parent_match.group(1) if parent_match else None,
        "attrs": {},
    }

    pending_setattr: list[str] = []
    for line in lines[1:]:
        if CREATE_NODE_ANY_RE.match(line):
            break
        if not INDENTED_LINE_RE.match(line):
            continue

        stripped = line.strip()
        if SET_ATTR_RE.match(line):
            if pending_setattr:
                command = " ".join(pending_setattr)
                parsed = parse_setattr_command(command)
                if parsed:
                    attr_name, value = parsed
                    mesh["attrs"][attr_name] = value
                pending_setattr = []
            pending_setattr.append(stripped)
        elif pending_setattr:
            pending_setattr.append(stripped)

        if pending_setattr and stripped.endswith(";"):
            command = " ".join(pending_setattr)
            parsed = parse_setattr_command(command)
            if parsed:
                attr_name, value = parsed
                mesh["attrs"][attr_name] = value
            pending_setattr = []

    if pending_setattr:
        command = " ".join(pending_setattr)
        parsed = parse_setattr_command(command)
        if parsed:
            attr_name, value = parsed
            mesh["attrs"][attr_name] = value

    return mesh


def parse_ma_file(ma_path: Path) -> list[dict[str, object]]:
    """Read a .ma file line by line and collect all mesh nodes."""
    meshes: list[dict[str, object]] = []
    current_block: list[str] = []

    with ma_path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\r\n")

            if CREATE_NODE_MESH_RE.match(line):
                if current_block:
                    meshes.append(parse_mesh_block(current_block))
                current_block = [line]
                continue

            if current_block:
                if CREATE_NODE_ANY_RE.match(line):
                    meshes.append(parse_mesh_block(current_block))
                    current_block = []
                else:
                    current_block.append(line)

    if current_block:
        meshes.append(parse_mesh_block(current_block))

    return meshes


def write_meshes_json(ma_path: Path, meshes: list[dict[str, object]]) -> Path:
    """Write <scene>_meshes.json next to the source .ma file."""
    scene_name = ma_path.stem
    output_path = ma_path.with_name(f"{scene_name}_meshes.json")
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(meshes, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return output_path


def collect_ma_files(path: Path) -> list[Path]:
    """Return .ma files from a single file path or every .ma in a directory."""
    if path.is_file():
        if path.suffix.lower() != ".ma":
            raise ValueError(f"Not a Maya ASCII file: {path}")
        return [path]

    if path.is_dir():
        files = sorted(path.rglob("*.ma"))
        if not files:
            raise ValueError(f"No .ma files found in: {path}")
        return files

    raise ValueError(f"Path does not exist: {path}")


def collect_mesh_warnings(meshes: list[dict[str, object]]) -> list[ParseWarning]:
    """Return non-fatal issues found while parsing mesh nodes."""
    warnings: list[ParseWarning] = []
    for mesh in meshes:
        name = str(mesh.get("name") or "")
        if not name:
            warnings.append(
                ParseWarning(
                    message="Found a mesh node without a name.",
                    reason=(
                        "The createNode mesh line did not include -n or -name. "
                        "Without a node name, the mesh cannot be referenced reliably."
                    ),
                )
            )
            continue
        if mesh.get("parent") is None:
            warnings.append(
                ParseWarning(
                    mesh_name=name,
                    message=f'Mesh "{name}" has no parent transform.',
                    reason=(
                        "The createNode mesh line did not include -p or -parent. "
                        "In Maya, mesh shapes should usually be parented under a transform."
                    ),
                )
            )
    return warnings


def process_ma_file(ma_file: Path) -> FileResult:
    """Parse a single .ma file and write its mesh JSON output."""
    result = FileResult(
        file=ma_file.name,
        path=str(ma_file.resolve()),
        status="ok",
    )

    try:
        meshes = parse_ma_file(ma_file)
        result.mesh_count = len(meshes)
        result.warnings = collect_mesh_warnings(meshes)
        output_path = write_meshes_json(ma_file, meshes)
        result.output = str(output_path.resolve())
    except Exception as exc:
        result.status = "error"
        result.error = f"{type(exc).__name__}: {exc}"
        result.error_reason = (
            "The file could not be parsed or written. "
            "Check that it is valid Maya ASCII text and that the output path is writable."
        )

    return result


def build_report(input_path: Path, results: list[FileResult]) -> ParseReport:
    """Aggregate per-file results into a general report."""
    passed = sum(1 for item in results if item.status == "ok")
    failed = len(results) - passed
    total_meshes = sum(item.mesh_count for item in results if item.status == "ok")
    total_warnings = sum(len(item.warnings) for item in results)

    return ParseReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        input_path=str(input_path.resolve()),
        total_files=len(results),
        passed=passed,
        failed=failed,
        total_meshes=total_meshes,
        total_warnings=total_warnings,
        files=results,
    )


def collect_report_errors(report: ParseReport) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for item in report.files:
        if item.status != "ok" and item.error:
            errors.append(
                {
                    "file": item.file,
                    "path": item.path,
                    "error": item.error,
                    "reason": item.error_reason or "Unknown error while processing the file.",
                }
            )
    return errors


def collect_report_warnings(report: ParseReport) -> list[dict[str, str | None]]:
    warnings: list[dict[str, str | None]] = []
    for item in report.files:
        for warning in item.warnings:
            warnings.append(
                {
                    "file": item.file,
                    "path": item.path,
                    "mesh_name": warning.mesh_name,
                    "message": warning.message,
                    "reason": warning.reason,
                }
            )
    return warnings


def report_output_dir(input_path: Path) -> Path:
    """Choose where general report files should be written."""
    resolved = input_path.resolve()
    return resolved.parent if resolved.is_file() else resolved


def write_report_files(report_dir: Path, report: ParseReport) -> tuple[Path, Path]:
    """Write JSON and plain-text summaries for the batch run."""
    json_path = report_dir / REPORT_JSON_NAME
    txt_path = report_dir / REPORT_TXT_NAME

    report_payload = {
        **asdict(report),
        "files": [file_result_to_dict(item) for item in report.files],
    }
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(report_payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    lines = build_local_report_lines(report)
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, txt_path


def build_local_report_lines(report: ParseReport) -> list[str]:
    lines = [
        "Maya ASCII mesh parse report",
        "=" * 32,
        f"Generated at : {report.generated_at}",
        f"Input path   : {report.input_path}",
        f"Total files  : {report.total_files}",
        f"Passed       : {report.passed}",
        f"Failed       : {report.failed}",
        f"Total meshes : {report.total_meshes}",
        f"Total warnings: {report.total_warnings}",
        "",
        "Files",
        "-" * 32,
    ]

    for item in report.files:
        status_label = "OK" if item.status == "ok" else "ERROR"
        lines.append(f"[{status_label}] {item.file}")
        lines.append(f"  Path       : {item.path}")
        if item.status == "ok":
            lines.append(f"  Meshes     : {item.mesh_count}")
            lines.append(f"  Output     : {item.output}")
            if item.warnings:
                lines.append(f"  Warnings   : {len(item.warnings)}")
                for warning in item.warnings:
                    lines.append(f"    - {warning.message}")
                    lines.append(f"      Why: {warning.reason}")
        else:
            lines.append(f"  Error      : {item.error}")
            if item.error_reason:
                lines.append(f"  Why        : {item.error_reason}")

    return lines


def write_general_report_next_to_script(report: ParseReport) -> tuple[Path, Path]:
    """Write a consolidated general report next to ma_to_json.py."""
    json_path = SCRIPT_DIR / GENERAL_REPORT_JSON_NAME
    txt_path = SCRIPT_DIR / GENERAL_REPORT_TXT_NAME

    errors = collect_report_errors(report)
    warnings = collect_report_warnings(report)

    payload = {
        "generated_at": report.generated_at,
        "input_path": report.input_path,
        "summary": {
            "total_files": report.total_files,
            "passed": report.passed,
            "failed": report.failed,
            "total_meshes": report.total_meshes,
            "total_warnings": report.total_warnings,
        },
        "errors": errors,
        "warnings": warnings,
        "files": [file_result_to_dict(item) for item in report.files],
    }

    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    lines = [
        "Maya ASCII general parse report",
        "=" * 34,
        f"Generated at   : {report.generated_at}",
        f"Input path     : {report.input_path}",
        f"Total files    : {report.total_files}",
        f"Passed         : {report.passed}",
        f"Failed         : {report.failed}",
        f"Total meshes   : {report.total_meshes}",
        f"Total warnings : {report.total_warnings}",
        "",
    ]

    if errors:
        lines.extend(["Errors", "-" * 34])
        for item in errors:
            lines.append(f"[ERROR] {item['file']}")
            lines.append(f"  Path   : {item['path']}")
            lines.append(f"  Error  : {item['error']}")
            lines.append(f"  Why    : {item['reason']}")
            lines.append("")
    else:
        lines.extend(["Errors", "-" * 34, "None", ""])

    if warnings:
        lines.extend(["Warnings", "-" * 34])
        for item in warnings:
            mesh_label = item["mesh_name"] or "unknown mesh"
            lines.append(f"[WARNING] {item['file']} -> {mesh_label}")
            lines.append(f"  Path    : {item['path']}")
            lines.append(f"  Message : {item['message']}")
            lines.append(f"  Why     : {item['reason']}")
            lines.append("")
    else:
        lines.extend(["Warnings", "-" * 34, "None", ""])

    lines.extend(["Files", "-" * 34])
    for item in report.files:
        status_label = "OK" if item.status == "ok" else "ERROR"
        warning_count = len(item.warnings)
        lines.append(
            f"[{status_label}] {item.file} | meshes: {item.mesh_count} | warnings: {warning_count}"
        )

    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, txt_path


def print_report_summary(
    report: ParseReport,
    json_path: Path,
    txt_path: Path,
    general_json_path: Path,
    general_txt_path: Path,
) -> None:
    """Print a compact run summary to stdout."""
    print()
    print("Parse report")
    print("-" * 12)
    print(f"Files processed : {report.total_files}")
    print(f"Passed          : {report.passed}")
    print(f"Failed          : {report.failed}")
    print(f"Total meshes    : {report.total_meshes}")
    print(f"Total warnings  : {report.total_warnings}")
    print(f"Local JSON      : {json_path}")
    print(f"Local text      : {txt_path}")
    print(f"General JSON    : {general_json_path}")
    print(f"General text    : {general_txt_path}")

    if report.failed:
        print()
        print("Failed files:")
        for item in report.files:
            if item.status != "ok":
                print(f"  - {item.file}: {item.error}")

    if report.total_warnings:
        print()
        print("Warnings:")
        for item in collect_report_warnings(report):
            mesh_label = item["mesh_name"] or "unknown mesh"
            print(f"  - {item['file']} ({mesh_label}): {item['message']}")


def process_path(input_path: Path) -> ParseReport:
    """Parse one or many .ma files and generate mesh JSON plus a general report."""
    ma_files = collect_ma_files(input_path)
    results: list[FileResult] = []

    for ma_file in ma_files:
        result = process_ma_file(ma_file)
        results.append(result)

        if result.status == "ok":
            warning_suffix = f" ({len(result.warnings)} warning(s))" if result.warnings else ""
            print(
                f"[OK] {result.file}: {result.mesh_count} mesh node(s) "
                f"-> {Path(result.output).name}{warning_suffix}"
            )
        else:
            print(f"[ERROR] {result.file}: {result.error}", file=sys.stderr)

    report = build_report(input_path, results)
    json_path, txt_path = write_report_files(report_output_dir(input_path), report)
    general_json_path, general_txt_path = write_general_report_next_to_script(report)
    print_report_summary(report, json_path, txt_path, general_json_path, general_txt_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract createNode mesh blocks from Maya ASCII (.ma) files."
    )
    parser.add_argument(
        "path",
        type=Path,
        help="Path to a .ma file or a folder containing .ma files",
    )
    args = parser.parse_args()

    try:
        report = process_path(args.path.resolve())
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        traceback.print_exc()
        return 1

    return 0 if report.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
