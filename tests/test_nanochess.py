from io import BytesIO
from pathlib import Path

import chess
import chess.engine
import chess.pgn
import pytest
from PIL import Image, ImageSequence

from src.errors import MissingAnalysisError
from src.nanochess import CreateGifFromPGN
from src.types import BoardTheme, BoardThemes, PieceTheme
from src.utils import PGN


DATA_DIR = Path(__file__).parent / "data" / "games"


def _read_game(name: str) -> chess.pgn.Game:
    with (DATA_DIR / name).open(encoding="utf-8") as handle:
        game = chess.pgn.read_game(handle)
    assert game is not None
    return game


def _annotate_game(game: chess.pgn.Game) -> chess.pgn.Game:
    class StubEngine:
        def __init__(self) -> None:
            self.calls = 0

        def analyse(self, board: chess.Board, engine_limit: chess.engine.Limit) -> dict:
            self.calls += 1
            cp = min(self.calls * 10, 300)
            return {
                "score": chess.engine.PovScore(chess.engine.Cp(cp), board.turn),
                "depth": 10,
            }

    return PGN(game).add_analysis(StubEngine(), chess.engine.Limit(depth=1))


def test_generate_returns_gif_bytes_for_game_fixture() -> None:
    game = _read_game("A Night at the Opera.pgn")
    gif = CreateGifFromPGN(game)

    output = gif.generate()

    assert isinstance(output, BytesIO)
    image = Image.open(output)
    assert image.format == "GIF"
    assert image.size == (480, 480)
    assert image.n_frames == game.end().ply() + 1


def test_generate_writes_gif_to_file(tmp_path: Path) -> None:
    game = _read_game("Nerves of Steel.pgn")
    gif = CreateGifFromPGN(game)
    destination = tmp_path / "nerves.gif"

    result = gif.generate(str(destination))

    assert result is None
    assert destination.exists()
    image = Image.open(destination)
    assert image.format == "GIF"


def test_generate_with_headers_respects_composed_frame_size() -> None:
    game = _read_game("Squeeze Play.pgn")
    gif = CreateGifFromPGN(game)
    gif.board_size = 320
    gif.add_headers(24)

    output = gif.generate()

    image = Image.open(output)
    assert image.size == (320, 368)


def test_generate_with_reverse_board_and_custom_theme() -> None:
    game = _read_game("The Game of the Century.pgn")
    gif = CreateGifFromPGN(game)
    gif.board_size = 318
    gif.reverse_board()
    gif.square_colors = BoardThemes.GREEN
    gif.piece_theme = PieceTheme.DEFAULT

    output = gif.generate()

    image = Image.open(output)
    assert image.size == (312, 312)
    assert image.n_frames == game.end().ply() + 1


def test_square_colors_accept_custom_mapping() -> None:
    game = _read_game("A Night at the Opera.pgn")
    gif = CreateGifFromPGN(game)

    gif.square_colors = {
        chess.WHITE: "#ffffff",
        chess.BLACK: "#000000",
    }

    assert gif.square_colors == BoardTheme("#ffffff", "#000000")


def test_generate_with_analysis_bar_and_graph_on_annotated_game() -> None:
    game = _annotate_game(_read_game("A Night at the Opera.pgn"))
    gif = CreateGifFromPGN(game)
    gif.board_size = 240
    gif.add_analysis_bar(24)
    gif.add_analysis_graph(48)
    gif.add_headers(16)

    output = gif.generate()

    image = Image.open(output)
    assert image.size == (264, 320)
    assert image.n_frames == game.end().ply() + 1


def test_analysis_features_require_eval_annotations() -> None:
    game = _read_game("Nerves of Steel.pgn")
    gif = CreateGifFromPGN(game)

    with pytest.raises(MissingAnalysisError):
        gif.add_analysis_bar()

    with pytest.raises(MissingAnalysisError):
        gif.add_analysis_graph()

    with pytest.raises(MissingAnalysisError):
        gif.enable_nags()


def test_enable_nags_raises_not_implemented_when_analysis_exists() -> None:
    game = _annotate_game(_read_game("Squeeze Play.pgn"))
    gif = CreateGifFromPGN(game)

    gif.enable_nags()

    assert gif._nag is True


def test_enable_arrows_sets_flag() -> None:
    game = _read_game("A Night at the Opera.pgn")
    gif = CreateGifFromPGN(game)

    gif.enable_arrows()

    assert gif._arrows is True


def test_configure_nags_updates_policy() -> None:
    game = _annotate_game(_read_game("A Night at the Opera.pgn"))
    gif = CreateGifFromPGN(game)

    gif.configure_nags(
        enabled={"blunder", "brilliant"},
        thresholds={"blunder": -0.4},
        positive_thresholds={"brilliant": 0.4},
        sides={chess.WHITE},
    )

    assert gif._nag_enabled == {"blunder", "brilliant"}
    assert gif._nag_negative_thresholds["blunder"] == -0.4
    assert gif._nag_positive_thresholds["brilliant"] == 0.4
    assert gif._nag_sides == {chess.WHITE}


def test_configure_nags_rejects_invalid_names_and_sides() -> None:
    game = _annotate_game(_read_game("A Night at the Opera.pgn"))
    gif = CreateGifFromPGN(game)

    with pytest.raises(ValueError, match="Unsupported NAG names"):
        gif.configure_nags(enabled={"bad"})

    with pytest.raises(ValueError, match="Unsupported negative-threshold"):
        gif.configure_nags(thresholds={"correct": -0.1})

    with pytest.raises(ValueError, match="Unsupported positive-threshold"):
        gif.configure_nags(positive_thresholds={"mistake": 0.1})

    with pytest.raises(ValueError, match="Unsupported sides"):
        gif.configure_nags(sides={2})


def test_property_validation_matches_current_public_api() -> None:
    game = _read_game("A Night at the Opera.pgn")
    gif = CreateGifFromPGN(game)

    with pytest.raises(ValueError, match="BoardTheme or BoardThemes"):
        gif.square_colors = "brown"

    with pytest.raises(ValueError, match="PieceTheme"):
        gif.piece_theme = "default"


def test_classify_nag_respects_enabled_names_and_side_filter() -> None:
    game = _annotate_game(_read_game("A Night at the Opera.pgn"))
    gif = CreateGifFromPGN(game)
    gif.enable_nags()
    nodes = gif._iter_nodes()

    baseline = [gif._classify_nag(node) for node in nodes if node.move is not None]
    assert any(name is not None for name in baseline)

    gif.configure_nags(enabled={"brilliant"}, sides={chess.BLACK})
    filtered = [gif._classify_nag(node) for node in nodes if node.move is not None]
    assert all(name in {None, "brilliant"} for name in filtered)


def test_classify_nag_respects_threshold_overrides() -> None:
    game = _annotate_game(_read_game("A Night at the Opera.pgn"))
    gif = CreateGifFromPGN(game)
    gif.enable_nags()
    nodes = [node for node in gif._iter_nodes() if node.move is not None]

    baseline = [gif._classify_nag(node) for node in nodes]
    gif.configure_nags(
        enabled={"blunder", "mistake", "inaccuracy"},
        thresholds={"inaccuracy": -0.0001, "mistake": -0.0002, "blunder": -0.0003},
    )
    aggressive = [gif._classify_nag(node) for node in nodes]

    assert sum(name is not None for name in aggressive) >= sum(
        name is not None for name in baseline
    )


def test_generate_holds_final_position_with_longer_last_frame_duration() -> None:
    game = _read_game("Nerves of Steel.pgn")
    gif = CreateGifFromPGN(game)

    output = gif.generate()

    image = Image.open(output)
    durations = [frame.info.get("duration") for frame in ImageSequence.Iterator(image)]

    assert len(durations) == game.end().ply() + 1
    assert durations[-2] == 500
    assert durations[-1] == 10500


def test_generate_with_arrows_and_nags_on_annotated_game() -> None:
    game = _annotate_game(_read_game("A Night at the Opera.pgn"))
    gif = CreateGifFromPGN(game)
    gif.enable_arrows()
    gif.enable_nags()

    output = gif.generate()

    image = Image.open(output)
    assert image.format == "GIF"
    assert image.n_frames == game.end().ply() + 1
