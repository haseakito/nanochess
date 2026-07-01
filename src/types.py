from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple

import chess


class Coordinate(NamedTuple):
    x: int
    y: int


class PieceTheme(Enum):
    DEFAULT = "default"


@dataclass
class BoardTheme:
    white: str = "#f0d9b5"
    black: str = "#b58863"

    def square_color(self, color: chess.Color):
        return self.white if color is chess.WHITE else self.black


class BoardThemes(Enum):
    GREEN = ("#ebecd0", "#739552")
    BLUE = ("#eae9d2", "#4b7399")
    BROWN = ("#f0d9b5", "#b58863")
    PURPLE = ("#f0f1f0", "#8476ba")
