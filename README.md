"Mel, let's steal some apples" - Lionel Hampton (A Song is Born)

Totten is a chess program that catalogs imported games. It catalogs these games based on the ECO, opening, and variation. The Mixed Collections feature allows you to create "playlists" of games you can analyze. Engine options and patterns features analyze and evaluate selected games.

## Installation

Use this order for a new installation:

1. Get the project files from GitHub: visit https://github.com/marcususa/Totten, then near the **About** section in the upper-right area, click the **Code** dropdown (not the **Code** tab in the top navigation), choose **Download ZIP**, and extract the downloaded ZIP. Alternatively, clone the repository with Git. Git is required for cloning, but not for downloading the ZIP.
2. Install Python 3.10 or newer and make sure Tkinter is available. Tkinter comes with many Python distributions; on Debian or Ubuntu, install the system package `python3-tk` if it is missing. Some Linux distributions also package `venv` separately (for example, Debian/Ubuntu's `python3-venv`).
3. Open a terminal in the project directory and create and activate a virtual environment.

   macOS/Linux:

   ```sh
   python3 -m venv ~/venv
   source ~/venv/bin/activate
   ```

   Windows PowerShell:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

4. With the environment activated, install Totten's Python packages from the project directory. This single command installs the listed packages together.

   macOS/Linux:

   ```sh
   python3 -m pip install customtkinter python-chess tkcalendar Pillow CairoSVG duckdb
   ```

   Windows PowerShell:

   ```powershell
   python -m pip install customtkinter python-chess tkcalendar Pillow CairoSVG duckdb
   ```

   Packages in that command, in order:

   `customtkinter` · `python-chess` · `tkcalendar` · `Pillow` · `CairoSVG` · `duckdb`

   - `customtkinter` provides the app's interface widgets.
   - `python-chess` provides chess, PGN, and engine support; the code imports it as `chess`.
   - `tkcalendar` provides the calendar widget.
   - `Pillow` provides image handling; the code imports it as `PIL`.
   - `CairoSVG` converts SVG graphics for the pattern and image features.
   - `duckdb` is Totten's preferred database engine, so install it when the computer supports it. Totten checks it using the active Python interpreter and selects it when it can be imported and pass a basic connection check; otherwise Totten falls back to Python's built-in `sqlite3`.

   `pip` also installs the Python dependencies of these packages. Tkinter is provided by Python or your operating system, not by `pip`; on Debian or Ubuntu, install `python3-tk` if it is missing.

   If `pip` cannot install DuckDB on a computer, install the other packages without `duckdb`; Totten can still run using SQLite. When DuckDB is usable, Totten stores its catalog in `personal_catalog.duckdb`; with the fallback it uses `personal_catalog.sqlite3`. Existing database files are not automatically converted when switching backends.

   DuckDB may speed up database work on large catalogs, but importing PGN files also involves parsing and rewriting every game, so using DuckDB does not guarantee a faster overall import.

5. In PyCharm, select the existing virtual-environment interpreter for the project:
   - macOS/Linux: `~/venv/bin/python`
   - Windows: `.venv\Scripts\python.exe`

6. In a terminal, navigate to the extracted `Totten` folder—the folder containing `main.py`—and launch Totten from the activated environment. Alternatively, run `main.py` in PyCharm using the selected interpreter:

   macOS/Linux:

   ```sh
   python3 main.py
   ```

   Windows PowerShell:

   ```powershell
   python main.py
   ```

For later terminal sessions, activate the same environment again before launching Totten. Chess engine executables are native binaries, not Python packages; Totten looks for them in `engines/`. Git is also needed for the GitHub sync feature; downloading an archive does not require Git.

## GitHub sync

Choose **File → Sync to GitHub...**, enter the URL of an empty GitHub repository you control, and save it as the sync destination. Git authentication uses your configured Git credential manager or SSH key. The sync window previews local changes before you confirm; it commits those changes, rebases on the remote branch, and pushes. Review the preview carefully: catalog, PGN, and preference files may contain personal data.

Future development will include the exploration of relationships between chess patterns and music theory.

If interested or you have any questions, you can reach out to me at the following email address.

progrockfrog@yahoo.com

______________________________

Legal stuff below so I don't get into trouble. I am a law abiding atheist. Mao is pretty cool too sometimes.

# Stockfish 19 Binaries

This repository provides pre-compiled Windows and Linux binaries for **Stockfish 19**, a free and strong UCI chess engine.

- **Official Website:** [stockfishchess.org](https://stockfishchess.org)
- **Official Source Repository:** [official-stockfish/Stockfish](https://github.com/official-stockfish/Stockfish)

## License
This project and its binaries are licensed under the **GNU General Public License v3.0 (GPLv3)**. See the [Copying.txt](Copying.txt) file for details.
