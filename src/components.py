from importlib.resources import files
from io import BytesIO
from math import atan2, cos, sin, sqrt
from typing import Dict, Iterable, Optional, Tuple

import chess
import chess.engine
import chess.pgn
from PIL import Image, ImageColor, ImageDraw, ImageFont

from .errors import MoveOutOfRangeError
from .types import BoardTheme, Coordinate, PieceTheme


def _asset_package() -> str:
    package = __package__ or "src"
    return f"{package}.assets"


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(value, maximum))


def _square_is_light(square: chess.Square) -> bool:
    return (chess.square_file(square) + chess.square_rank(square)) % 2 == 1


def _score_to_centipawns(
    score: chess.engine.PovScore | chess.engine.Score | int | float,
    turn: chess.Color = chess.WHITE,
    mate_score: int = 1000,
) -> float:
    if isinstance(score, chess.engine.PovScore):
        return float(score.pov(turn).score(mate_score=mate_score) or 0)
    if isinstance(score, chess.engine.Score):
        return float(score.score(mate_score=mate_score) or 0)
    return float(score)


def _default_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        font_bytes = (
            files(_asset_package())
            .joinpath("fonts/JetBrainsMono-Regular.ttf")
            .read_bytes()
        )
        return ImageFont.truetype(BytesIO(font_bytes), size)
    except OSError:
        return ImageFont.load_default()


def _rotate_point(point: Coordinate, radians: float, origin: Coordinate) -> Coordinate:
    x, y = point
    ox, oy = origin
    qx = int(round(ox + cos(radians) * (x - ox) + sin(radians) * (y - oy)))
    qy = int(round(oy - sin(radians) * (x - ox) + cos(radians) * (y - oy)))
    return Coordinate(qx, qy)


def _angle_between_points(point1: Coordinate, point2: Coordinate) -> float:
    return -atan2(point2.y - point1.y, point2.x - point1.x)


def _shorten_segment(
    start: Coordinate, end: Coordinate, pixels: int
) -> tuple[Coordinate, Coordinate]:
    dx = end.x - start.x
    dy = end.y - start.y
    length = sqrt((dx * dx) + (dy * dy))
    if length == 0:
        return start, end
    scale = max(length - pixels, 0) / length
    return start, Coordinate(
        int(round(start.x + (dx * scale))),
        int(round(start.y + (dy * scale))),
    )


class Component:
    def __init__(self) -> None:
        self.canvas: Image.Image

    def image(self) -> Image.Image:
        return self.canvas


class Componenet(Component):
    pass


class Canvas:
    """
    Stitches the components together into a final frame

    :param int board: Board size in pixels
    :param Optional[int] analysis_bar: Analysis bar width in pixels
    :param Optional[int] analysis_graph: Graph height in pixels
    :param Optional[int] headers: Header heights in pixels
    :param bool reverse: White at the top if True, at the bottom if False
    """

    def __init__(
        self,
        board: int,
        analysis_bar: Optional[int],
        analysis_graph: Optional[int],
        headers: Optional[int],
        reverse: bool,
    ):
        self.board_size: int = board
        self.bar_size: int = 0 if analysis_bar is None else analysis_bar
        self.graph_size: int = 0 if analysis_graph is None else analysis_graph
        self.header_size: int = 0 if headers is None else headers
        self.reverse = reverse
        self._canvas = Image.new("RGBA", self.size(), (0, 0, 0, 0))

    def size(self) -> Tuple[int, int]:
        return (
            self.board_size + self.bar_size,
            self.board_size + self.graph_size + (self.header_size * 2),
        )

    def add_board(self, board: Image.Image) -> None:
        self._canvas.paste(board, (0, self.header_size), board)

    def add_bar(self, bar: Image.Image) -> None:
        self._canvas.paste(bar, (self.board_size, self.header_size), bar)

    def add_graph(self, graph: Image.Image) -> None:
        self._canvas.paste(graph, (0, self.size()[1] - self.graph_size), graph)

    def add_headers(self, top: Image.Image, bottom: Image.Image) -> None:
        self._canvas.paste(top, (0, 0), top)
        self._canvas.paste(bottom, (0, self.header_size + self.board_size), bottom)

    def image(self) -> Image.Image:
        return self._canvas


class AssetImage:
    """
    Loads an image from the assets directory or the cache

    :param str name: filename
    :param int size: size in pixels to resize the image to
    """

    _images: Dict[str, Image.Image] = {}

    def __init__(self, name: str, size: int):
        self._name = name
        self._size = size

    def image(self) -> Image.Image:
        """
        Returns the loaded image

        :return Image.Image: PIL Image object containing the loaded image
        """
        imgname = f"{self._name}-{self._size}"
        try:
            return self._images[imgname]
        except KeyError:
            asset = files(_asset_package()).joinpath(f"{self._name}.png").read_bytes()
            img = Image.open(BytesIO(asset))
            resized = img.convert("RGBA").resize(
                (self._size, self._size), Image.Resampling.LANCZOS
            )
            self._images[imgname] = resized
            return resized


class Piece(AssetImage):
    """Maps a ``chess.Piece`` to the corresponding asset filename."""

    def __init__(
        self, piece: chess.Piece, size: int, theme: PieceTheme = PieceTheme.DEFAULT
    ):
        name = f"pieces/{theme.value}/{self.get_piece_string(piece)}"
        super().__init__(name, size)

    def get_piece_string(self, piece: chess.Piece) -> str:
        p = piece.symbol()
        return f"{'w' if p.isupper() else 'b'}{p.lower()}"


class Annotation(AssetImage):
    def __init__(self, name: str, size: int):
        super().__init__(f"annotations/{name}", size)


class Board(Component):
    def __init__(
        self,
        size: int,
        board: Optional[chess.Board] = None,
        *,
        game: Optional[chess.pgn.Game] = None,
        ply: Optional[int] = None,
        theme: Optional[BoardTheme] = None,
        piece_theme: PieceTheme = PieceTheme.DEFAULT,
        reverse: bool = False,
        coordinates: bool = False,
        last_move: Optional[chess.Move] = None,
        highlight: str = "#f6f669",
        highlight_alpha: int = 108,
    ) -> None:
        super().__init__()
        self.size = size
        self.theme = theme or BoardTheme()
        self.piece_theme = piece_theme
        self.reverse = reverse
        self.coordinates = coordinates
        self.square_size = size // 8
        self.highlight = highlight
        self.highlight_alpha = highlight_alpha
        self.last_move = last_move
        self._arrows: list[tuple[chess.Square, chess.Square, str]] = []
        self._nags: list[tuple[str, chess.Square]] = []
        self.board = self._resolve_board(board, game=game, ply=ply)
        self.canvas = self._render()

    def _resolve_board(
        self,
        board: Optional[chess.Board],
        *,
        game: Optional[chess.pgn.Game],
        ply: Optional[int],
    ) -> chess.Board:
        if board is not None and game is not None:
            raise ValueError("Provide either board or game, not both")
        if board is not None:
            return board.copy(stack=False)
        if game is None:
            return chess.Board()

        resolved = game.board()
        moves = list(game.mainline_moves())
        target_ply = len(moves) if ply is None else ply
        if target_ply < 0 or target_ply > len(moves):
            raise MoveOutOfRangeError(target_ply, len(moves))
        for move in moves[:target_ply]:
            resolved.push(move)
        if self.last_move is None and target_ply > 0:
            self.last_move = moves[target_ply - 1]
        return resolved

    def _render(self) -> Image.Image:
        canvas = Image.new("RGBA", (self.size, self.size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)

        for square in chess.SQUARES:
            square_color = self.theme.square_color(_square_is_light(square))
            top_left = self._square_origin(square)
            bottom_right = Coordinate(
                top_left.x + self.square_size, top_left.y + self.square_size
            )
            draw.rectangle((top_left, bottom_right), fill=square_color)

        if self.last_move is not None:
            for square in (self.last_move.from_square, self.last_move.to_square):
                self._draw_square_highlight(draw, square)

        for square, piece in self.board.piece_map().items():
            position = self._square_origin(square)
            piece_image = Piece(piece, self.square_size, self.piece_theme).image()
            canvas.alpha_composite(piece_image, (position.x, position.y))

        for from_square, to_square, color in self._arrows:
            self._draw_arrow(canvas, from_square, to_square, color)

        for name, square in self._nags:
            self._draw_nag(canvas, name, square)

        if self.coordinates:
            self._draw_coordinates(draw)

        return canvas

    def _draw_square_highlight(
        self, draw: ImageDraw.ImageDraw, square: chess.Square
    ) -> None:
        top_left = self._square_origin(square)
        bottom_right = Coordinate(
            top_left.x + self.square_size, top_left.y + self.square_size
        )
        fill = (*ImageColor.getrgb(self.highlight), self.highlight_alpha)
        draw.rectangle((top_left, bottom_right), fill=fill)

    def _square_origin(self, square: chess.Square) -> Coordinate:
        file_index = chess.square_file(square)
        rank_index = chess.square_rank(square)
        if self.reverse:
            x = (7 - file_index) * self.square_size
            y = rank_index * self.square_size
        else:
            x = file_index * self.square_size
            y = (7 - rank_index) * self.square_size
        return Coordinate(x, y)

    def _square_center(self, square: chess.Square) -> Coordinate:
        origin = self._square_origin(square)
        offset = self.square_size // 2
        return Coordinate(origin.x + offset, origin.y + offset)

    def _draw_arrow(
        self,
        canvas: Image.Image,
        from_square: chess.Square,
        to_square: chess.Square,
        color: str,
    ) -> None:
        start = self._square_center(from_square)
        end = self._square_center(to_square)
        rgba = (*ImageColor.getrgb(color), 100)
        mask = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(mask)

        if from_square == to_square:
            radius = max(6, self.square_size // 3)
            box = (
                start.x - radius,
                start.y - radius,
                start.x + radius,
                start.y + radius,
            )
            draw.ellipse(box, outline=rgba, width=max(2, self.square_size // 10))
            canvas.alpha_composite(mask)
            return

        shaft_width = max(4, self.square_size // 4)
        _, shortened_end = _shorten_segment(start, end, self.square_size // 2)
        draw.line((start, shortened_end), fill=rgba, width=shaft_width)

        angle = _angle_between_points(start, end)
        head_tip = end
        left_base = _rotate_point(
            Coordinate(
                int(round(end.x - (self.square_size / 2))),
                int(round(end.y - (self.square_size / 3))),
            ),
            angle,
            head_tip,
        )
        right_base = _rotate_point(
            Coordinate(
                int(round(end.x - (self.square_size / 2))),
                int(round(end.y + (self.square_size / 3))),
            ),
            angle,
            head_tip,
        )
        draw.polygon([head_tip, left_base, right_base], fill=rgba)
        canvas.alpha_composite(mask)

    def _draw_nag(self, canvas: Image.Image, name: str, square: chess.Square) -> None:
        size = max(12, self.square_size // 2)
        position = self._square_origin(square)
        nag = Annotation(name, size).image()
        x = position.x + int(
            self.square_size * (0.75 if position.x < (self.square_size * 7) else 0.5)
        )
        y = position.y - int(self.square_size * (0.25 if position.y > 0 else 0))
        canvas.alpha_composite(
            nag,
            (x, y),
        )

    def _draw_coordinates(self, draw: ImageDraw.ImageDraw) -> None:
        font = _default_font(max(10, self.square_size // 5))
        files_iter: Iterable[str] = reversed("abcdefgh") if self.reverse else "abcdefgh"
        ranks_iter: Iterable[str] = (
            map(str, range(1, 9)) if self.reverse else map(str, range(8, 0, -1))
        )

        for index, file_name in enumerate(files_iter):
            x = (index * self.square_size) + self.square_size - 10
            y = self.size - 14
            draw.text((x, y), file_name, font=font, fill="#333333", anchor="ra")

        for index, rank_name in enumerate(ranks_iter):
            x = 6
            y = (index * self.square_size) + 6
            draw.text((x, y), rank_name, font=font, fill="#333333")

    def draw_arrow(
        self, from_square: chess.Square, to_square: chess.Square, color: str
    ) -> None:
        self._arrows.append((from_square, to_square, color))
        self.canvas = self._render()

    def draw_nag(self, name: str, square: chess.Square) -> None:
        self._nags.append((name, square))
        self.canvas = self._render()


class Headers(Component):
    def __init__(
        self,
        width: int,
        height: int,
        top_text: str = "",
        bottom_text: str = "",
        *,
        reverse: bool = False,
        background: str = "#111111",
        text_color: str = "#f4f4f4",
    ) -> None:
        super().__init__()
        self.width = width
        self.height = height
        self.top_text = bottom_text if reverse else top_text
        self.bottom_text = top_text if reverse else bottom_text
        self.background = background
        self.text_color = text_color
        self.canvas = self._render()

    def _render_strip(self, text: str) -> Image.Image:
        strip = Image.new("RGBA", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(strip)
        font = _default_font(max(12, self.height // 3))
        draw.text(
            (self.height // 3, self.height // 2),
            text,
            fill=self.text_color,
            font=font,
            anchor="lm",
        )
        return strip

    def _render(self) -> Image.Image:
        canvas = Image.new("RGBA", (self.width, self.height * 2), (0, 0, 0, 0))
        canvas.alpha_composite(self._render_strip(self.top_text), (0, 0))
        canvas.alpha_composite(self._render_strip(self.bottom_text), (0, self.height))
        return canvas

    def split(self) -> Tuple[Image.Image, Image.Image]:
        return (
            self.canvas.crop((0, 0, self.width, self.height)),
            self.canvas.crop((0, self.height, self.width, self.height * 2)),
        )


class EvalBar(Component):
    def __init__(
        self,
        width: int,
        height: int,
        score: chess.engine.PovScore | chess.engine.Score | int | float,
        *,
        reverse: bool = False,
        light_color: str = "#f7f7f7",
        dark_color: str = "#151515",
        marker_color: str = "#c62828",
        mate_score: int = 1000,
    ) -> None:
        super().__init__()
        self.width = width
        self.height = height
        self.score = _score_to_centipawns(score, chess.WHITE, mate_score=mate_score)
        self.reverse = reverse
        self.light_color = light_color
        self.dark_color = dark_color
        self.marker_color = marker_color
        self.mate_score = mate_score
        self.canvas = self._render()

    def _render(self) -> Image.Image:
        canvas = Image.new("RGBA", (self.width, self.height), self.dark_color)
        draw = ImageDraw.Draw(canvas)

        normalized = (
            _clamp(self.score, -self.mate_score, self.mate_score) + self.mate_score
        ) / (self.mate_score * 2)
        light_height = int(round(self.height * normalized))
        if self.reverse:
            draw.rectangle((0, 0, self.width, light_height), fill=self.light_color)
            marker_y = light_height
        else:
            draw.rectangle(
                (0, self.height - light_height, self.width, self.height),
                fill=self.light_color,
            )
            marker_y = self.height - light_height

        draw.line((0, marker_y, self.width, marker_y), fill=self.marker_color, width=2)
        return canvas


class Graph(Component):
    def __init__(
        self,
        width: int,
        height: int,
        evaluations: Iterable[chess.engine.PovScore | chess.engine.Score | int | float],
        *,
        background: str = "#ffffff",
        line_color: str = "#2f6fed",
        axis_color: str = "#b0b0b0",
        fill_color: Optional[str] = "#dbe7ff",
        mate_score: int = 1000,
    ) -> None:
        super().__init__()
        self.width = width
        self.height = height
        self.background = background
        self.line_color = line_color
        self.axis_color = axis_color
        self.fill_color = fill_color
        self.mate_score = mate_score
        self.evaluations = [
            _score_to_centipawns(score, chess.WHITE, mate_score=mate_score)
            for score in evaluations
        ]
        self.canvas = self._render()

    def _render(self) -> Image.Image:
        canvas = Image.new("RGBA", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(canvas)
        center_y = self.height // 2
        draw.line((0, center_y, self.width, center_y), fill=self.axis_color, width=1)

        if not self.evaluations:
            return canvas

        if len(self.evaluations) == 1:
            x_positions = [self.width // 2]
        else:
            step = self.width / (len(self.evaluations) - 1)
            x_positions = [
                int(round(index * step)) for index in range(len(self.evaluations))
            ]

        points = []
        for x, evaluation in zip(x_positions, self.evaluations):
            normalized = (
                _clamp(evaluation, -self.mate_score, self.mate_score) / self.mate_score
            )
            y = int(round(center_y - (normalized * (self.height / 2))))
            points.append((x, y))

        if self.fill_color is not None and len(points) > 1:
            polygon = [(points[0][0], center_y), *points, (points[-1][0], center_y)]
            draw.polygon(polygon, fill=self.fill_color)

        if len(points) == 1:
            x, y = points[0]
            radius = 2
            draw.ellipse(
                (x - radius, y - radius, x + radius, y + radius), fill=self.line_color
            )
        else:
            draw.line(points, fill=self.line_color, width=2)

        return canvas
