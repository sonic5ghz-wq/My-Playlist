#!/usr/bin/env python3
"""Sort M3U channel entries by name, placing symbol-led names last."""

from pathlib import Path
import sys


def channel_name(extinf: str) -> str:
    quoted = False
    for index, character in enumerate(extinf):
        if character == '"':
            quoted = not quoted
        elif character == "," and not quoted:
            name = extinf[index + 1 :].strip()
            if name:
                return name
            break
    raise ValueError(f"Missing channel name in {extinf.rstrip()!r}")


def channel_sort_key(name: str) -> tuple[int, int, str]:
    """Sort normally, then place requested music channels at the very end."""
    last_channels = ("9xm", "8xm", "9x jalwa")
    normalized_name = name.casefold().strip()

    if normalized_name in last_channels:
        return (2, last_channels.index(normalized_name), normalized_name)

    return (
        1 if not name or not name[0].isalnum() else 0,
        0,
        normalized_name,
    )


def sort_playlist(path: Path) -> bool:
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    starts = [index for index, line in enumerate(lines) if line.startswith("#EXTINF:")]
    if not starts:
        raise ValueError(f"No #EXTINF channel entries found in {path}")

    header = lines[: starts[0]]
    blocks = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        block = lines[start:end]
        blocks.append((channel_name(block[0]), block))

    sorted_content = "".join(header + [line for _, block in sorted(blocks, key=lambda item: channel_sort_key(item[0])) for line in block]).rstrip() + "\n"
    if sorted_content == original:
        return False
    path.write_text(sorted_content, encoding="utf-8")
    return True


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: sort_m3u.py <playlist-path>")
    changed = sort_playlist(Path(sys.argv[1]))
    print("Sorted playlist." if changed else "Playlist is already sorted.")


if __name__ == "__main__":
    main()
