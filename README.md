# CodeWarsSyncer

CodeWarsSyncer downloads the solutions from your Codewars account, organizes them by rank and language, and synchronizes them with a GitHub repository.

The application opens a private Chrome window for authentication. You can sign in with GitHub or any other method supported by Codewars. Login credentials and session cookies are not written to disk.

## Features

- Interactive Codewars login through Chrome
- Automatic download of completed solutions
- Solutions organized into rank folders such as `3-kyu` and `6-kyu`
- Automatic file extensions based on the solution language
- Preservation of multiple submissions for the same kata and language
- An automatically updated README with rank and language statistics
- Safe Git commits and GitHub pushes without force-pushing
- Clear errors for expired sessions, network failures, and unexpected HTML changes
- Support for Windows through the included `run.bat` launcher

## Requirements

- Windows 10 or newer
- Python 3.9 or newer
- Google Chrome
- Git
- A Codewars account
- A GitHub repository for your synchronized solutions

During Python installation, enable the **Add Python to PATH** option. Git must also be available from the command line.

## Installation

1. Download or clone this repository.
2. Install the Python dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

   On Windows, you can skip this manual command because `run.bat` installs the dependencies automatically.

## Usage

1. Double-click `run.bat`.
2. Enter your Codewars username. A complete Codewars profile URL is also accepted.
3. Sign in using the Chrome window opened by the application.
4. Keep the browser window open until the login is detected.
5. On the first run, paste the HTTPS URL of the GitHub repository that will store your solutions, for example:

   ```text
   https://github.com/username/codewars-solutions.git
   ```

The GitHub repository used for solutions should initially be empty. If it already contains commits, Git may reject the first push because the local and remote histories are unrelated. CodeWarsSyncer will not overwrite remote history with a force push.

Solutions are written to the `codewars_solutions` directory. Running the application again skips identical files, saves distinct submissions separately, and pushes only new changes.

You can also run the Python script directly:

```powershell
python scripts/codewars_sync.py
```

## How it works

1. The public Codewars API validates the username and reads the completed-kata count.
2. Selenium opens Chrome and waits for a successful Codewars login.
3. The authenticated browser cookies are transferred to an in-memory HTTP session.
4. The completed-solutions pages are downloaded and parsed with Beautiful Soup.
5. Source files are grouped by kata rank and saved with a language-specific extension.
6. The solutions README and its statistics tables are regenerated from the saved files.
7. The output directory is committed and pushed to the configured GitHub repository.

The official Codewars API exposes completed kata metadata but does not return solution source code. CodeWarsSyncer therefore reads the authenticated completed-solutions HTML pages. If Codewars changes that page structure, the scraper may need to be updated.

## Project structure

```text
CodeWarsSyncer/
|-- scripts/
|   `-- codewars_sync.py
|-- codewars_solutions/
|-- requirements.txt
|-- run.bat
`-- README.md
```

## Troubleshooting

### Python was not found

Install Python 3 from [python.org](https://www.python.org/downloads/) and enable **Add Python to PATH** during installation. Reopen the terminal or `run.bat` afterward.

### Chrome could not start

Install or update Google Chrome. Selenium manages the matching Chrome driver automatically.

### Login timed out

Run the application again and complete the Codewars login within five minutes. Do not close the automated Chrome window manually.

### Git commit failed

Configure your Git identity once:

```powershell
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

### GitHub push was rejected

Confirm that the repository URL is correct, that your Git credentials allow writing to it, and that the repository was created without an initial README, license, or `.gitignore` file.

## Privacy

Authentication takes place directly on Codewars in an incognito Chrome window. The application keeps session cookies only in memory for the duration of the synchronization and closes the browser after authentication. Never publish browser cookies, access tokens, or other credentials in a repository or issue report.
