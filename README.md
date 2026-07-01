# Nanochess

## Description
Nanochess turns a PGN into an animated GIF.

The current codebase supports:

- Board rendering from each PGN position
- Optional headers with player names and Elo
- Optional evaluation bar
- Optional evaluation graph
- Move arrows
- NAG overlays
- Board themes and piece themes
- Board reversal
- Engine annotations and ACPL calculation

Arrows and NAGs require the corresponding feature to be enabled. NAGs also require engine evaluation annotations on every ply.

## Installation

Install the package from PyPI:

```bash
pip install nanochess
```

## Examples
### Generate a GIF from a PGN

```python
import io
import chess.pgn

from nanochess import CreateGifFromPGN

pgn_string = "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6"
game = chess.pgn.read_game(io.StringIO(pgn_string))

gif = CreateGifFromPGN(game)
gif.generate("game.gif")
```

### Add headers and a custom board theme

```python
import io
import chess.pgn

from nanochess import BoardThemes, CreateGifFromPGN

game = chess.pgn.read_game(io.StringIO("1. e4 e5 2. Nf3 Nc6"))

gif = CreateGifFromPGN(game)
gif.board_size = 320
gif.square_colors = BoardThemes.GREEN
gif.add_headers(height=24)
gif.reverse_board()
gif.generate("themed.gif")
```

### Add analysis data, eval bar and graph

```python
import io
import chess.engine
import chess.pgn

from nanochess import CreateGifFromPGN
from nanochess.utils import PGN

game = chess.pgn.read_game(io.StringIO("1. e4 e5 2. Nf3 Nc6"))

with chess.engine.SimpleEngine.popen_uci("/path/to/stockfish") as engine:
    game = PGN(game).add_analysis(engine, chess.engine.Limit(depth=12))

gif = CreateGifFromPGN(game)
gif.add_analysis_bar(width=24)
gif.add_analysis_graph(height=48)
gif.generate("analysis.gif")
```

### Add move arrows and NAG overlays

```python
import io
import chess.engine
import chess.pgn

from nanochess import CreateGifFromPGN
from nanochess.utils import PGN

game = chess.pgn.read_game(io.StringIO("1. e4 e5 2. Nf3 Nc6"))

with chess.engine.SimpleEngine.popen_uci("/path/to/stockfish") as engine:
    game = PGN(game).add_analysis(engine, chess.engine.Limit(depth=12))

gif = CreateGifFromPGN(game)
gif.enable_arrows()
gif.enable_nags()
gif.generate("annotated.gif")
```

### Configure NAG behavior

```python
import io
import chess
import chess.engine
import chess.pgn

from nanochess import CreateGifFromPGN
from nanochess.utils import PGN

game = chess.pgn.read_game(io.StringIO("1. e4 e5 2. Nf3 Nc6"))

with chess.engine.SimpleEngine.popen_uci("/path/to/stockfish") as engine:
    game = PGN(game).add_analysis(engine, chess.engine.Limit(depth=12))

gif = CreateGifFromPGN(game)
gif.enable_nags()
gif.configure_nags(
    enabled={"blunder", "mistake", "inaccuracy", "brilliant"},
    thresholds={
        "blunder": -0.35,
        "mistake": -0.20,
        "inaccuracy": -0.08,
    },
    positive_thresholds={
        "brilliant": 0.30,
    },
    sides={chess.WHITE, chess.BLACK},
)
gif.generate("custom-nags.gif")
```
