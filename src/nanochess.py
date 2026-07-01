from io import BytesIO
from math import floor
from typing import Dict, List, Optional, Union

import chess
import chess.pgn

from .components import Board, Canvas, EvalBar, Graph, Headers
from .errors import MissingAnalysisError
from .types import BoardTheme, BoardThemes, PieceTheme
from .utils import PGN, eval


class CreateGifFromPGN:
    """
    Generate a GIF from a PGN game using the package's current rendering components.

    :param chess.pgn.Game game: Parsed PGN game.
    """

    def __init__(self, game: chess.pgn.Game):
        if game is None:
            raise ValueError("Provided game is not valid/empty")
        if game.end().ply() - game.ply() < 1:
            raise ValueError("Provided game does not have any moves.")

        self.board_size = 480
        self.square_colors = BoardThemes.BROWN
        self.frame_duration = 0.5
        self.max_eval = 1000

        self._reverse: bool = False
        self._arrows: bool = False
        self._nag: bool = False
        self.piece_theme = PieceTheme.DEFAULT
        self._bar_size: Optional[int] = None
        self._graph_size: Optional[int] = None
        self._header_size: Optional[int] = None
        self._graph_line_width: int = 2
        self._game_root: chess.pgn.Game = game
        self._nag_enabled = {"blunder", "mistake", "inaccuracy"}
        self._nag_negative_thresholds = {
            "blunder": -0.3,
            "mistake": -0.2,
            "inaccuracy": -0.1,
        }
        self._nag_positive_thresholds = {
            "brilliant": 0.3,
            "excellent": 0.2,
            "correct": 0.1,
        }
        self._nag_sides = {chess.WHITE, chess.BLACK}

    @property
    def board_size(self) -> int:
        return self._board_size

    @board_size.setter
    def board_size(self, bsize: int) -> None:
        self._board_size = floor(bsize / 8) * 8

    @property
    def square_colors(self) -> BoardTheme:
        return self._square_colors

    @square_colors.setter
    def square_colors(
        self, colors: Union[BoardTheme, BoardThemes, Dict[chess.Color, str]]
    ) -> None:
        if isinstance(colors, BoardTheme):
            self._square_colors = colors
        elif isinstance(colors, BoardThemes):
            self._square_colors = BoardTheme(*colors.value)
        elif isinstance(colors, dict):
            if chess.WHITE in colors and chess.BLACK in colors:
                self._square_colors = BoardTheme(
                    white=colors[chess.WHITE],
                    black=colors[chess.BLACK],
                )
            else:
                raise ValueError(
                    "Provided Dict did not contain keys for chess.WHITE and chess.BLACK"
                )
        else:
            raise ValueError(
                f"Colors should be an instance of BoardTheme or BoardThemes. Provided: {type(colors)}"
            )

    @property
    def piece_theme(self) -> PieceTheme:
        return self._piece_theme

    @piece_theme.setter
    def piece_theme(self, theme: PieceTheme) -> None:
        if not isinstance(theme, PieceTheme):
            raise ValueError(
                f"Theme should be an instance of PieceTheme. Provided: {type(theme)}"
            )
        self._piece_theme = theme

    @property
    def frame_duration(self) -> float:
        return self._frame_duration

    @frame_duration.setter
    def frame_duration(self, frame_duration: float) -> None:
        self._frame_duration = frame_duration

    @property
    def max_eval(self) -> int:
        return self._max_eval

    @max_eval.setter
    def max_eval(self, max_eval: int) -> None:
        self._max_eval = max_eval

    def add_analysis_bar(self, width: int = 30) -> None:
        if not PGN(self._game_root).has_analysis():
            raise MissingAnalysisError(
                "PGN did not contain evaluations for every half move"
            )
        self._bar_size = width

    def add_analysis_graph(self, height: int = 81, line_width: int = 2) -> None:
        if not PGN(self._game_root).has_analysis():
            raise MissingAnalysisError(
                "PGN did not contain evaluations for every half move"
            )
        self._graph_size = height
        self._graph_line_width = line_width

    def enable_nags(self) -> None:
        if not PGN(self._game_root).has_analysis():
            raise MissingAnalysisError(
                "PGN did not contain evaluations for every half move"
            )
        self._nag = True

    def configure_nags(
        self,
        *,
        enabled: Optional[set[str]] = None,
        thresholds: Optional[Dict[str, float]] = None,
        positive_thresholds: Optional[Dict[str, float]] = None,
        sides: Optional[set[chess.Color]] = None,
    ) -> None:
        valid_nags = {
            "blunder",
            "mistake",
            "inaccuracy",
            "brilliant",
            "excellent",
            "correct",
        }
        if enabled is not None:
            invalid = set(enabled) - valid_nags
            if invalid:
                raise ValueError(f"Unsupported NAG names: {sorted(invalid)}")
            self._nag_enabled = set(enabled)
        if thresholds is not None:
            invalid = set(thresholds) - {
                "blunder",
                "mistake",
                "inaccuracy",
            }
            if invalid:
                raise ValueError(
                    f"Unsupported negative-threshold NAG names: {sorted(invalid)}"
                )
            self._nag_negative_thresholds.update(thresholds)
        if positive_thresholds is not None:
            invalid = set(positive_thresholds) - {
                "brilliant",
                "excellent",
                "correct",
            }
            if invalid:
                raise ValueError(
                    f"Unsupported positive-threshold NAG names: {sorted(invalid)}"
                )
            self._nag_positive_thresholds.update(positive_thresholds)
        if sides is not None:
            invalid = set(sides) - {chess.WHITE, chess.BLACK}
            if invalid:
                raise ValueError(f"Unsupported sides: {sorted(invalid)}")
            self._nag_sides = set(sides)

    def add_headers(self, height: int = 20) -> None:
        self._header_size = height

    def reverse_board(self) -> None:
        self._reverse = True

    def enable_arrows(self) -> None:
        self._arrows = True

    def _iter_nodes(self) -> List[chess.pgn.ChildNode | chess.pgn.Game]:
        nodes: List[chess.pgn.ChildNode | chess.pgn.Game] = []
        node: chess.pgn.ChildNode | chess.pgn.Game = self._game_root
        while True:
            nodes.append(node)
            if node.next() is None:
                return nodes
            node = node.next()

    def _evaluation_series(self) -> List[float]:
        return [
            eval(node).white().score(mate_score=self.max_eval) or 0
            for node in self._iter_nodes()
        ]

    def _header_text(self) -> tuple[str, str]:
        white = self._game_root.headers.get("White", "White")
        black = self._game_root.headers.get("Black", "Black")
        white_elo = self._game_root.headers.get("WhiteElo")
        black_elo = self._game_root.headers.get("BlackElo")

        white_text = f"{white} ({white_elo})" if white_elo else white
        black_text = f"{black} ({black_elo})" if black_elo else black
        return white_text, black_text

    def _classify_nag(
        self, node: chess.pgn.ChildNode | chess.pgn.Game
    ) -> Optional[str]:
        if not self._nag or node.move is None or node.parent is None:
            return None

        mover = not node.turn()
        if mover not in self._nag_sides:
            return None

        prev = eval(node.parent).relative.wdl(
            model="sf",
            ply=node.parent.ply(),
        )
        curr_score = eval(node)
        curr = curr_score.pov(not curr_score.turn).wdl(
            model="sf",
            ply=node.ply(),
        )
        change = curr.expectation() - prev.expectation()

        for name, threshold in sorted(
            self._nag_negative_thresholds.items(),
            key=lambda item: item[1],
        ):
            if name in self._nag_enabled and change < threshold:
                return name

        for name, threshold in sorted(
            self._nag_positive_thresholds.items(),
            key=lambda item: item[1],
            reverse=True,
        ):
            if name in self._nag_enabled and change > threshold:
                return name

        return None

    def generate(self, output_file: Optional[str] = None) -> Optional[BytesIO]:
        frames = []
        graph_image = None

        if self._graph_size is not None:
            graph_image = Graph(
                self.board_size + (self._bar_size or 0),
                self._graph_size,
                self._evaluation_series(),
            ).image()

        white_header, black_header = self._header_text()

        for node in self._iter_nodes():
            board_image = Board(
                self.board_size,
                board=node.board(),
                theme=self.square_colors,
                piece_theme=self.piece_theme,
                reverse=self._reverse,
                last_move=node.move,
            )

            if self._arrows and node.move is not None:
                board_image.draw_arrow(
                    node.move.from_square,
                    node.move.to_square,
                    "#1f6feb",
                )
                if node.board().is_check():
                    king_square = node.board().king(node.board().turn)
                    if king_square is not None:
                        for checker in node.board().checkers():
                            board_image.draw_arrow(checker, king_square, "#d1242f")

            nag = self._classify_nag(node)
            if nag is not None:
                board_image.draw_nag(nag, node.move.to_square)

            frame = Canvas(
                self.board_size,
                self._bar_size,
                self._graph_size,
                self._header_size,
                self._reverse,
            )
            frame.add_board(board_image.image())

            if self._bar_size is not None:
                frame.add_bar(
                    EvalBar(
                        self._bar_size,
                        self.board_size,
                        eval(node).white(),
                        reverse=self._reverse,
                        mate_score=self.max_eval,
                    ).image()
                )

            if graph_image is not None:
                frame.add_graph(graph_image)

            if self._header_size is not None:
                headers = Headers(
                    frame.size()[0],
                    self._header_size,
                    white_header,
                    black_header,
                    reverse=self._reverse,
                )
                top, bottom = headers.split()
                frame.add_headers(top, bottom)

            frames.append(frame.image())

        last_frame = frames[-1].copy()
        for _ in range(20):
            frames.append(last_frame)

        target: BytesIO | str
        if output_file is None:
            target = BytesIO()
        else:
            target = output_file

        frames[0].save(
            target,
            format="GIF",
            append_images=frames[1:],
            optimize=True,
            save_all=True,
            duration=int(self.frame_duration * 1000),
            loop=0,
        )

        if output_file is None:
            target.seek(0)
            return target
        return None
