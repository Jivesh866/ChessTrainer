# Chess Repertoire

A local web app for building opening repertoires, using Flask, python-chess and the Lichess opening explorer.

## Setup

1. Install [uv](https://docs.astral.sh/uv/).
2. Create a Lichess personal API token at https://lichess.org/account/oauth/token (no scopes need to be ticked).
3. Copy the example env file and paste the token after `LICHESS_TOKEN=`:

       cp .env.example .env        # Windows: copy .env.example .env

4. Run:

       uv sync
       uv run --env-file .env app.py

5. Open http://127.0.0.1:5000

## Use

- Click a piece, then a destination, or click a row in the explorer. The move is added to the repertoire.
- Click moves under "In your repertoire" to follow saved lines.
- Name the repertoire and press Save. Files go to `repertoires/<name>.pgn`; saving with an existing name overwrites it.
- You can drop your own PGN files into `repertoires/` and load them (first game only).

## Drill mode

Press **Start drill** to practise the open repertoire. Lines come in random order, the app plays the other side, and you play your moves on the board. The move list, PGN and explorer are hidden. A line where you made a mistake or pressed **Show answer** is repeated at the end. Progress is saved in `repertoires/progress.json`.

Lines follow a spaced repetition schedule: a line you get right when due comes back after 1, 3, 7, 14 and then 30 days; a mistake resets it to today. Only the first attempt in a session counts. Extending a line makes it a new line.

## Engine

Install Stockfish, then press the **Stockfish** button (green: running, grey: off, red: failed).

- macOS: `brew install stockfish`
- Ubuntu/Debian: `sudo apt install stockfish`
- Windows: download from https://stockfishchess.org/download/ and set `STOCKFISH_PATH` in `.env` to the full path of the `.exe`, in single quotes

## Notes, import and export

- Notes are saved as PGN comments. Click outside the box to keep a note.
- **Import PGN** merges all games in a file into one new repertoire. It uses the file's colour if it has one, otherwise the side at the bottom of the board.
- **Export PGN** downloads the open repertoire.
- Arrow keys: left goes back, right follows the first saved move, up returns to the start.
- Work is autosaved to `repertoires/autosave.json`; press **Save** to keep it under a name.

## Tests

    uv run pytest

## Notes

- Single-user local tool: all browser tabs share one open repertoire. Do not expose it to the internet.
- Saved PGNs are ignored by git. Remove that line from `.gitignore` to version them.