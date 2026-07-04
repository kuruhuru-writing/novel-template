#!/usr/bin/env python3
"""Собирает чистую рукопись из 04-manuscript/ в 08-output/manuscript.md.

Скрипт использует только стандартную библиотеку Python.
Порядок определяется цифровыми префиксами файлов и папок.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PREFIX_RE = re.compile(r"^(?P<prefix>\d{3})-(?P<name>.+)$")
FRONTMATTER_RE = re.compile(r"\A---\s*\n(?P<body>.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
OBSIDIAN_COMMENT_RE = re.compile(r"%%.*?%%", re.DOTALL)
DRAFT_HEADING_RE = re.compile(r"(?m)^##\s+Draft\s*$")
H1_RE = re.compile(r"(?m)^#\s+(.+?)\s*$")


class BuildError(RuntimeError):
    """Критическая ошибка структуры, мешающая надёжной сборке."""


@dataclass
class BuildReport:
    units: int = 0
    scenes: int = 0
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_scalar(raw: str) -> Any:
    value = raw.strip()
    if not value:
        return ""
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    lowered = value.lower()
    if lowered in {"true", "yes", "on"}:
        return True
    if lowered in {"false", "no", "off"}:
        return False
    if lowered in {"null", "none", "~"}:
        return None
    return value


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Минимальный парсер верхнеуровневых scalar YAML-полей.

    Он намеренно не заменяет полноценный YAML-парсер, но достаточен для
    полей шаблона и не создаёт внешних зависимостей.
    """
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text

    data: dict[str, Any] = {}
    for line in match.group("body").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in line:
            continue
        # В MVP читаются только верхнеуровневые ключи без отступа.
        if line[:1].isspace():
            continue
        key, raw_value = line.split(":", 1)
        data[key.strip()] = parse_scalar(raw_value)
    return data, text[match.end() :]


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise BuildError(f"Файл не в UTF-8: {path}") from exc
    except OSError as exc:
        raise BuildError(f"Не удалось прочитать файл: {path}: {exc}") from exc


def numeric_prefix(path: Path) -> int | None:
    stem = path.stem if path.is_file() else path.name
    match = PREFIX_RE.match(stem)
    return int(match.group("prefix")) if match else None


def ordered_children(directory: Path) -> list[Path]:
    items: list[Path] = []
    prefixes: dict[int, list[Path]] = {}

    for child in directory.iterdir():
        if child.name.startswith("."):
            continue
        if child.name in {"000-guide.md", "000-book.md", "000-unit.md"}:
            continue
        if child.is_file() and child.suffix.lower() != ".md":
            continue

        prefix = numeric_prefix(child)
        if prefix is None:
            # Ненумерованные элементы внутри manuscript считаются служебными.
            continue
        prefixes.setdefault(prefix, []).append(child)
        items.append(child)

    duplicates = {p: paths for p, paths in prefixes.items() if len(paths) > 1}
    if duplicates:
        details = "; ".join(
            f"{prefix:03d}: {', '.join(p.name for p in paths)}"
            for prefix, paths in sorted(duplicates.items())
        )
        raise BuildError(f"Одинаковые префиксы в {directory}: {details}")

    return sorted(items, key=lambda p: (numeric_prefix(p) or 0, p.name.casefold()))


def title_from_meta(meta: dict[str, Any], body: str, fallback: str) -> str:
    title = str(meta.get("title") or "").strip()
    if title:
        return title
    match = H1_RE.search(body)
    if match:
        return match.group(1).strip()
    clean = PREFIX_RE.sub(r"\g<name>", fallback)
    return clean


def extract_draft(path: Path, report: BuildReport) -> tuple[dict[str, Any], str]:
    text = read_text(path)
    meta, body = parse_frontmatter(text)

    if str(meta.get("type") or "").strip() not in {"", "scene"}:
        report.warnings.append(f"Неожиданный type у сцены {path}: {meta.get('type')}")

    match = DRAFT_HEADING_RE.search(body)
    if not match:
        raise BuildError(f"В сцене отсутствует заголовок '## Draft': {path}")

    draft = body[match.end() :].lstrip("\n")
    draft = OBSIDIAN_COMMENT_RE.sub("", draft).strip()
    if not draft:
        report.warnings.append(f"Пустой Draft: {path}")
    return meta, draft


def compile_directory(
    directory: Path,
    *,
    depth: int,
    report: BuildReport,
    is_root: bool = False,
) -> list[str]:
    output: list[str] = []

    if is_root:
        meta_path = directory / "000-book.md"
    else:
        meta_path = directory / "000-unit.md"

    if not meta_path.exists():
        raise BuildError(f"Нет обязательного файла {meta_path.name}: {directory}")

    meta_text = read_text(meta_path)
    meta, meta_body = parse_frontmatter(meta_text)
    if meta.get("include_in_manuscript") is False:
        report.skipped.append(str(directory))
        return output

    include_title = bool(meta.get("include_title", not is_root))
    if include_title:
        title = title_from_meta(meta, meta_body, directory.name)
        heading_level = min(max(depth, 1), 6)
        output.append(f"{'#' * heading_level} {title}")
        report.units += 1

    for child in ordered_children(directory):
        prefix = numeric_prefix(child)
        if prefix is not None and prefix >= 900:
            report.skipped.append(str(child))
            continue

        if child.is_dir():
            output.extend(
                compile_directory(
                    child,
                    depth=depth + 1,
                    report=report,
                    is_root=False,
                )
            )
            continue

        meta, draft = extract_draft(child, report)
        if meta.get("include_in_manuscript") is False:
            report.skipped.append(str(child))
            continue
        if draft:
            output.append(draft)
        report.scenes += 1

    return output


def resolve_project_root(script_path: Path) -> Path:
    # .../90-system/tools/compile_manuscript.py -> project root
    return script_path.resolve().parents[2]


def build(source: Path, output: Path) -> BuildReport:
    if not source.is_dir():
        raise BuildError(f"Каталог рукописи не найден: {source}")

    report = BuildReport()
    blocks = compile_directory(source, depth=1, report=report, is_root=True)
    manuscript = "\n\n".join(block.strip() for block in blocks if block.strip()).strip()
    if manuscript:
        manuscript += "\n"

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(manuscript, encoding="utf-8", newline="\n")
    return report


def main() -> int:
    project_root = resolve_project_root(Path(__file__))
    parser = argparse.ArgumentParser(description="Собрать Markdown-рукопись.")
    parser.add_argument(
        "--source",
        type=Path,
        default=project_root / "04-manuscript",
        help="Каталог исходной рукописи.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "08-output" / "manuscript.md",
        help="Путь итогового Markdown-файла.",
    )
    args = parser.parse_args()

    try:
        report = build(args.source.resolve(), args.output.resolve())
    except BuildError as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ОШИБКА ФАЙЛОВОЙ СИСТЕМЫ: {exc}", file=sys.stderr)
        return 1

    print(f"Рукопись собрана: {args.output.resolve()}")
    print(f"Структурных заголовков: {report.units}")
    print(f"Сцен включено: {report.scenes}")
    print(f"Пропущено элементов: {len(report.skipped)}")
    if report.warnings:
        print("Предупреждения:")
        for warning in report.warnings:
            print(f"  - {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
