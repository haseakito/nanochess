from pathlib import Path

import chess
import chess.engine
import chess.pgn
import pytest

from src.errors import MissingAnalysisError
from src.utils import PGN, eval


DATA_DIR = Path(__file__).parent / "data"


def _read_games(path: Path) -> list[chess.pgn.Game]:
    games = []
    with path.open(encoding="utf-8") as handle:
        while True:
            game = chess.pgn.read_game(handle)
            if game is None:
                return games
            games.append(game)


def test_pgn_rejects_none() -> None:
    with pytest.raises(ValueError, match="not valid/empty"):
        PGN(None)


def test_pgn_rejects_empty_game_fixture() -> None:
    with (DATA_DIR / "test_empty.pgn").open(encoding="utf-8") as handle:
        game = chess.pgn.read_game(handle)

    with pytest.raises(ValueError, match="not valid/empty"):
        PGN(game)


def test_has_analysis_true_for_fixtures_with_eval_annotations() -> None:
    games = _read_games(DATA_DIR / "test_eval_annotations.pgn")

    assert PGN(games[0]).has_analysis() is True
    assert PGN(games[1]).has_analysis() is True


def test_has_analysis_false_when_annotation_is_missing() -> None:
    games = _read_games(DATA_DIR / "test_eval_annotations.pgn")

    assert PGN(games[2]).has_analysis() is False


def test_has_analysis_false_for_clock_only_fixture() -> None:
    games = _read_games(DATA_DIR / "test_clock.pgn")

    assert PGN(games[0]).has_analysis() is False


def test_acpl_returns_expected_values_for_annotated_fixture() -> None:
    games = _read_games(DATA_DIR / "test_eval_annotations.pgn")

    acpl = PGN(games[1]).acpl()

    assert acpl == {
        chess.WHITE: 176,
        chess.BLACK: 232,
    }


def test_acpl_raises_when_analysis_is_missing() -> None:
    games = _read_games(DATA_DIR / "test_clock.pgn")

    with pytest.raises(MissingAnalysisError):
        PGN(games[0]).acpl()


def test_export_round_trips_fixture_headers() -> None:
    games = _read_games(DATA_DIR / "test_eval_annotations.pgn")

    exported = PGN(games[0]).export()

    assert '[White "Gioachino Greco"]' in exported
    assert "Qxf7#" in exported


def test_str_returns_exported_pgn() -> None:
    games = _read_games(DATA_DIR / "test_eval_annotations.pgn")

    pgn = PGN(games[0])
    assert str(pgn) == pgn.export()


def test_eval_returns_pov_score_for_annotated_position() -> None:
    games = _read_games(DATA_DIR / "test_eval_annotations.pgn")

    score = eval(games[0])

    assert isinstance(score, chess.engine.PovScore)
    assert score.white().score(mate_score=1000) == 32


def test_eval_raises_when_annotation_is_missing_and_not_mate() -> None:
    games = _read_games(DATA_DIR / "test_clock.pgn")

    with pytest.raises(MissingAnalysisError):
        eval(games[0])


def test_eval_returns_mate_score_for_checkmate_position_without_annotation() -> None:
    games = _read_games(DATA_DIR / "test_eval_annotations.pgn")

    score = eval(games[0].end())

    assert score.relative == chess.engine.Mate(0)


def test_add_analysis_decorates_each_node() -> None:
    games = _read_games(DATA_DIR / "test_clock.pgn")
    pgn = PGN(games[0])

    class StubEngine:
        def __init__(self) -> None:
            self.calls = 0

        def analyse(self, board: chess.Board, engine_limit: chess.engine.Limit) -> dict:
            self.calls += 1
            return {
                "score": chess.engine.PovScore(chess.engine.Cp(self.calls), board.turn),
                "depth": 12,
            }

    engine = StubEngine()
    result = pgn.add_analysis(engine, chess.engine.Limit(depth=1))

    assert result is games[0]
    assert engine.calls == games[0].end().ply() + 1
    assert PGN(games[0]).has_analysis() is True
