from io import StringIO

import chess
import chess.engine
import chess.pgn
import pytest
from PIL import Image

from src.components import Board, Canvas, EvalBar, Graph, Headers, Piece
from src.errors import MoveOutOfRangeError
from src.types import BoardTheme


def test_canvas_size_and_composition() -> None:
    canvas = Canvas(160, 20, 24, 12, False)
    board = Image.new("RGBA", (160, 160), "#112233")
    bar = Image.new("RGBA", (20, 160), "#445566")
    graph = Image.new("RGBA", (180, 24), "#778899")
    top = Image.new("RGBA", (180, 12), "#abcdef")
    bottom = Image.new("RGBA", (180, 12), "#fedcba")

    canvas.add_board(board)
    canvas.add_bar(bar)
    canvas.add_graph(graph)
    canvas.add_headers(top, bottom)

    image = canvas.image()
    assert image.size == (180, 208)
    assert image.getpixel((10, 20)) == (17, 34, 51, 255)
    assert image.getpixel((170, 20)) == (68, 85, 102, 255)
    assert image.getpixel((10, 190)) == (119, 136, 153, 255)
    assert image.getpixel((10, 5)) == (171, 205, 239, 255)
    assert image.getpixel((10, 180)) == (254, 220, 186, 255)


def test_piece_image_loads_from_assets() -> None:
    image = Piece(chess.Piece(chess.KING, chess.WHITE), 32).image()
    assert image.size == (32, 32)


def test_board_renders_starting_position() -> None:
    board = Board(160, board=chess.Board())
    image = board.image()
    assert image.size == (160, 160)
    assert image.getbbox() is not None


def test_board_accepts_game_and_ply() -> None:
    game = chess.pgn.read_game(StringIO("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6"))
    board = Board(160, game=game, ply=3)

    assert (
        board.board.fen()
        == "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
    )
    assert board.last_move == chess.Move.from_uci("g1f3")


def test_board_raises_for_out_of_range_ply() -> None:
    game = chess.pgn.read_game(StringIO("1. e4 e5"))

    with pytest.raises(MoveOutOfRangeError):
        Board(160, game=game, ply=99)


def test_board_rejects_board_and_game_together() -> None:
    game = chess.pgn.read_game(StringIO("1. e4 e5"))

    with pytest.raises(ValueError, match="either board or game"):
        Board(160, board=chess.Board(), game=game)


def test_board_highlights_last_move() -> None:
    board = chess.Board.empty()
    move = chess.Move.from_uci("e2e4")

    image = Board(160, board=board, last_move=move).image()
    assert image.getpixel((90, 90)) != image.getpixel((50, 90))


def test_board_reverse_changes_square_origin() -> None:
    normal = Board(160, board=chess.Board())
    reversed_board = Board(160, board=chess.Board(), reverse=True)

    assert normal._square_origin(chess.A1) == (0, 140)
    assert reversed_board._square_origin(chess.A1) == (140, 0)


def test_board_draw_arrow_adds_overlay() -> None:
    board = Board(160, board=chess.Board.empty())
    before = board.image().copy()

    board.draw_arrow(chess.E2, chess.E4, "#1f6feb")

    assert before.getpixel((90, 90)) != board.image().getpixel((90, 90))


def test_board_draw_nag_adds_overlay() -> None:
    board = Board(160, board=chess.Board.empty())
    before = board.image().copy()

    board.draw_nag("blunder", chess.E4)

    assert before.getpixel((105, 80)) != board.image().getpixel((105, 80))


def test_headers_render_and_split() -> None:
    headers = Headers(200, 18, "White", "Black")
    top, bottom = headers.split()

    assert headers.image().size == (200, 36)
    assert top.size == (200, 18)
    assert bottom.size == (200, 18)


def test_headers_reverse_swaps_text_order() -> None:
    headers = Headers(200, 18, "White", "Black", reverse=True)

    assert headers.top_text == "Black"
    assert headers.bottom_text == "White"


def test_eval_bar_renders_balanced_position_half_and_half_by_default() -> None:
    bar = EvalBar(20, 100, 0)
    image = bar.image()

    assert image.getpixel((10, 95)) == (247, 247, 247, 255)
    assert image.getpixel((10, 5)) == (21, 21, 21, 255)


def test_eval_bar_reverse_flips_orientation() -> None:
    bar = EvalBar(20, 100, 1000, reverse=True)
    image = bar.image()

    assert image.getpixel((10, 5)) == (247, 247, 247, 255)


def test_graph_with_no_evaluations_draws_only_axis() -> None:
    graph = Graph(120, 60, [])
    image = graph.image()

    assert image.size == (120, 60)
    assert image.getpixel((10, 30)) == (176, 176, 176, 255)
    assert image.getpixel((10, 10)) == (255, 255, 255, 255)


def test_graph_accepts_pov_scores() -> None:
    scores = [
        chess.engine.PovScore(chess.engine.Cp(50), chess.WHITE),
        chess.engine.PovScore(chess.engine.Cp(-25), chess.WHITE),
    ]

    graph = Graph(120, 60, scores)
    assert graph.image().size == (120, 60)
    assert graph.image().getbbox() is not None


def test_board_uses_custom_theme_square_colors() -> None:
    board = Board(
        160,
        board=chess.Board.empty(),
        theme=BoardTheme("#ffffff", "#000000"),
    )
    image = board.image()

    assert image.getpixel((10, 10)) == (255, 255, 255, 255)
    assert image.getpixel((30, 10)) == (0, 0, 0, 255)
