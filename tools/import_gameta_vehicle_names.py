"""Import Chinese vehicle names from Gameta's server-rendered vehicle index.

The site exposes the vehicle cards in the initial HTML response.  No browser
automation or Nuxt payload evaluation is needed.  The output deliberately
keeps Gameta's slug separate from the game's internal model name because a
slug can contain a manufacturer or a year prefix.

Examples:
    python tools/import_gameta_vehicle_names.py \
        --input build/gameta-vehicles.html
    python tools/import_gameta_vehicle_names.py --output data/vehicle_names.zh-Hans.tsv
"""

from __future__ import annotations

import argparse
import csv
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen


DEFAULT_URL = "https://gameta.gg/zh-hans/gta6/vehicles/"
DEFAULT_OUTPUT = Path("data/vehicle_names.zh-Hans.tsv")


class VehicleCardParser(HTMLParser):
    """Read the stable fields from each ``a.vc`` card."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, str]] = []
        self._card: dict[str, str] | None = None
        self._card_depth = 0
        self._name_depth: int | None = None
        self._name_parts: list[str] = []

    @staticmethod
    def _has_class(attrs: list[tuple[str, str | None]], value: str) -> bool:
        classes = dict(attrs).get("class", "") or ""
        return value in classes.split()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a" and self._has_class(attrs, "vc"):
            if self._card is not None:
                self._finish_card()
            attr = dict(attrs)
            self._card = {
                "slug": attr.get("id", ""),
                "url": attr.get("href", ""),
                "image_slug": "",
                "chinese_name": "",
            }
            self._card_depth = 1
            return

        if self._card is None:
            return

        self._card_depth += 1
        if tag == "img" and not self._card["image_slug"]:
            src = dict(attrs).get("src", "") or ""
            marker = "/media/vehicles/game/"
            if marker in src:
                self._card["image_slug"] = src.split(marker, 1)[1].split(".", 1)[0]
        elif tag == "b" and self._name_depth is None:
            self._name_depth = self._card_depth
            self._name_parts.clear()

    def handle_endtag(self, tag: str) -> None:
        if self._card is None:
            return

        if self._name_depth is not None and self._card_depth == self._name_depth and tag == "b":
            name = " ".join("".join(self._name_parts).split())
            if name:
                self._card["chinese_name"] = name
            self._name_depth = None
            self._name_parts.clear()

        self._card_depth -= 1
        if tag == "a" and self._card_depth == 0:
            self._finish_card()

    def handle_data(self, data: str) -> None:
        if self._name_depth is not None:
            self._name_parts.append(data)

    def _finish_card(self) -> None:
        if self._card is not None and self._card["slug"] and self._card["chinese_name"]:
            self.cards.append(self._card)
        self._card = None
        self._card_depth = 0
        self._name_depth = None
        self._name_parts.clear()

    def close(self) -> None:
        super().close()
        if self._card is not None:
            self._finish_card()


def load_source(source: str) -> bytes:
    path = Path(source)
    if path.is_file():
        return path.read_bytes()
    request = Request(source, headers={"User-Agent": "gta6master vehicle-name importer"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def write_tsv(cards: list[dict[str, str]], output: Path, source_url: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(("gameta_slug", "chinese_name", "image_slug", "gameta_url", "source"))
        for card in cards:
            url = card["url"]
            if url.startswith("/"):
                url = "https://gameta.gg" + url
            writer.writerow((
                card["slug"],
                card["chinese_name"],
                card["image_slug"],
                url,
                source_url,
            ))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", help="HTML file or URL", default=DEFAULT_URL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--source-url", default=DEFAULT_URL,
                        help="Canonical source URL recorded in the TSV")
    args = parser.parse_args()

    try:
        content = load_source(args.input).decode("utf-8")
    except (OSError, UnicodeError, ValueError) as error:
        print(f"cannot read {args.input}: {error}", file=sys.stderr)
        return 2

    parser = VehicleCardParser()
    parser.feed(content)
    parser.close()
    cards = parser.cards
    if not cards:
        print("no vehicle cards found", file=sys.stderr)
        return 1

    write_tsv(cards, args.output, args.source_url)
    print(f"wrote {len(cards)} vehicle names to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
