from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote, unquote

import requests
from bs4 import BeautifulSoup, Tag
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By


CODEWARS_BASE_URL = "https://www.codewars.com"
REQUEST_TIMEOUT_SECONDS = 30
LOGIN_TIMEOUT_SECONDS = 300
MAX_SOLUTION_PAGES = 1000
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "codewars_solutions"

EXTENSION_MAP = {
    "agda": ".agda",
    "bf": ".bf",
    "c": ".c",
    "clojure": ".clj",
    "cobol": ".cob",
    "coffeescript": ".coffee",
    "commonlisp": ".lisp",
    "cpp": ".cpp",
    "crystal": ".cr",
    "csharp": ".cs",
    "dart": ".dart",
    "elixir": ".ex",
    "elm": ".elm",
    "erlang": ".erl",
    "factor": ".factor",
    "fsharp": ".fs",
    "go": ".go",
    "groovy": ".groovy",
    "haskell": ".hs",
    "java": ".java",
    "javascript": ".js",
    "julia": ".jl",
    "kotlin": ".kt",
    "lua": ".lua",
    "nasm": ".asm",
    "objc": ".m",
    "ocaml": ".ml",
    "pascal": ".pas",
    "perl": ".pl",
    "php": ".php",
    "powershell": ".ps1",
    "prolog": ".pl",
    "python": ".py",
    "r": ".r",
    "racket": ".rkt",
    "ruby": ".rb",
    "rust": ".rs",
    "scala": ".scala",
    "shell": ".sh",
    "solidity": ".sol",
    "sql": ".sql",
    "swift": ".swift",
    "typescript": ".ts",
    "vb": ".vb",
}

WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class SyncError(RuntimeError):
    """An expected, user-facing synchronization error."""


def sanitize_filename(filename: str, max_length: int = 140) -> str:
    """Return a Windows-safe and reasonably portable filename stem."""
    clean = re.sub(r'[\\/*?:"<>|\x00-\x1f]', "_", filename)
    clean = re.sub(r"\s+", "_", clean).strip(" ._")
    clean = clean[:max_length].rstrip(" ._") or "untitled"
    if clean.upper() in WINDOWS_RESERVED_NAMES:
        clean = f"_{clean}"
    return clean


def normalize_username(username: str) -> str:
    """Accept either a username or a pasted Codewars profile URL."""
    username = username.strip().rstrip("/")
    match = re.search(r"codewars\.com/users/([^/?#]+)", username, re.IGNORECASE)
    if match:
        username = unquote(match.group(1))
    if not username or any(char in username for char in "/?#"):
        raise SyncError("Please enter a valid Codewars username.")
    return username


def get_completed_count(username: str) -> Optional[int]:
    """Validate the user and obtain the public completed-kata count."""
    encoded_username = quote(username, safe="")
    url = f"{CODEWARS_BASE_URL}/api/v1/users/{encoded_username}"
    try:
        response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        print(f"[Warning] Could not check the Codewars API: {exc}")
        return None

    if response.status_code == 404:
        raise SyncError(f"Codewars user not found: {username}")
    try:
        response.raise_for_status()
        payload = response.json()
        return int(payload["codeChallenges"]["totalCompleted"])
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        print(f"[Warning] Could not read the Codewars API response: {exc}")
        return None


def _browser_is_logged_in(driver: webdriver.Chrome) -> bool:
    """Check for account controls after the OAuth/sign-in redirect completes."""
    if "/users/sign_in" in driver.current_url:
        return False

    selectors = (
        "a[href*='/users/sign_out']",
        "form[action*='/users/sign_out']",
        "a[href*='/dashboard']",
    )
    return any(driver.find_elements(By.CSS_SELECTOR, selector) for selector in selectors)


def create_authenticated_session(username: str) -> requests.Session:
    """Open Codewars login in Chrome and copy its authenticated cookies to requests."""
    print("\n[Browser] Opening a secure login window...")
    options = webdriver.ChromeOptions()
    options.add_argument("--incognito")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])

    try:
        driver = webdriver.Chrome(options=options)
    except WebDriverException as exc:
        raise SyncError(
            "Could not start Chrome. Make sure Google Chrome is installed and up to date."
        ) from exc

    try:
        driver.get(f"{CODEWARS_BASE_URL}/users/sign_in")
        try:
            driver.maximize_window()
        except WebDriverException:
            pass

        print("=" * 62)
        print(" Log in to your Codewars account (GitHub login is supported).")
        print(" Keep this window open; login will be detected automatically.")
        print("=" * 62)

        deadline = time.monotonic() + LOGIN_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if _browser_is_logged_in(driver):
                break
            time.sleep(1)
        else:
            raise SyncError("The 5-minute login timeout has expired.")

        session = requests.Session()
        user_agent = driver.execute_script("return navigator.userAgent")
        session.headers.update(
            {
                "User-Agent": user_agent,
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "text/html,application/xhtml+xml",
            }
        )
        for cookie in driver.get_cookies():
            session.cookies.set(
                cookie["name"],
                cookie["value"],
                domain=cookie.get("domain"),
                path=cookie.get("path", "/"),
            )

        if not any(cookie.name == "_session_id" for cookie in session.cookies):
            raise SyncError("Could not obtain the Codewars session cookie.")

        print("[Browser] Login detected; session cookies transferred successfully.")
        return session
    finally:
        driver.quit()


def fetch_solutions_page(
    session: requests.Session, username: str, page: int
) -> BeautifulSoup:
    """Fetch one authenticated completed-solutions HTML page."""
    encoded_username = quote(username, safe="")
    url = (
        f"{CODEWARS_BASE_URL}/users/{encoded_username}"
        f"/completed_solutions?page={page}"
    )
    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise SyncError(f"Could not fetch solutions page {page + 1}: {exc}") from exc

    if "/users/sign_in" in response.url or response.status_code in (401, 403):
        raise SyncError("The Codewars session is invalid or has expired.")

    return BeautifulSoup(response.content, "html.parser")


def extract_solution_blocks(soup: BeautifulSoup) -> list[Tag]:
    """Support both known Codewars solution-container class variants."""
    return list(soup.select("div.list-item-solutions, div.list-item.solutions"))


def _detect_language(code_element: Tag) -> str:
    language = str(code_element.get("data-language", "")).strip().lower()
    if language:
        return language
    for class_name in code_element.get("class", []):
        match = re.match(r"(?:language|lang)-(.+)", class_name, re.IGNORECASE)
        if match:
            return match.group(1).lower()
    return "txt"


def parse_solution_block(block: Tag) -> dict[str, str]:
    """Extract title, rank, language and source code from one solution block."""
    title_link = block.select_one(".item-title a")
    title = title_link.get_text(" ", strip=True) if title_link else "Unknown Title"

    title_container = block.select_one(".item-title")
    title_text = title_container.get_text(" ", strip=True) if title_container else ""
    rank_match = re.search(r"\b(\d+\s*(?:kyu|dan))\b", title_text, re.IGNORECASE)
    rank = rank_match.group(1).lower().replace(" ", "-") if rank_match else "unknown-rank"

    code_element = block.select_one("code[data-language]") or block.find("code")
    if code_element is None:
        raise SyncError(f"Could not find the source code element for '{title}'.")

    code = code_element.get_text().strip("\r\n")
    if not code.strip():
        raise SyncError(f"The source code for '{title}' is empty.")

    return {
        "title": title,
        "kyu": rank,
        "language": _detect_language(code_element),
        "code": code,
    }


def _choose_solution_path(solution: dict[str, str], output_dir: Path) -> Path:
    """Avoid overwriting a different submission with the same kata/language name."""
    extension = EXTENSION_MAP.get(solution["language"], ".txt")
    directory = output_dir / sanitize_filename(solution["kyu"], max_length=40)
    directory.mkdir(parents=True, exist_ok=True)
    stem = sanitize_filename(solution["title"])

    for suffix in range(1, 10_000):
        filename = f"{stem}{extension}" if suffix == 1 else f"{stem}_{suffix}{extension}"
        candidate = directory / filename
        if not candidate.exists():
            return candidate
        try:
            if candidate.read_text(encoding="utf-8") == solution["code"]:
                return candidate
        except OSError as exc:
            raise SyncError(f"Could not read the existing solution file: {candidate}") from exc

    raise SyncError(f"Could not generate a suitable filename for '{solution['title']}'.")


def save_solution(solution: dict[str, str], output_dir: Path) -> tuple[Path, bool]:
    """Save a solution without replacing a different existing submission."""
    path = _choose_solution_path(solution, output_dir)
    if path.exists():
        return path.relative_to(output_dir), False
    try:
        with path.open("w", encoding="utf-8", newline="\n") as file:
            file.write(solution["code"])
    except OSError as exc:
        raise SyncError(f"Could not write the solution file: {path}") from exc
    return path.relative_to(output_dir), True


def process_page(
    session: requests.Session, username: str, page: int, output_dir: Path
) -> tuple[int, int, str]:
    soup = fetch_solutions_page(session, username, page)
    blocks = extract_solution_blocks(soup)
    if not blocks:
        return 0, 0, ""

    new_files = 0
    fingerprints: list[str] = []
    for index, block in enumerate(blocks, start=1):
        solution = parse_solution_block(block)
        relative_path, created = save_solution(solution, output_dir)
        new_files += int(created)
        fingerprints.append(
            f"{solution['title']}|{solution['language']}|{len(solution['code'])}"
        )
        state = "New" if created else "Unchanged"
        print(f"  [{index}/{len(blocks)}] {state}: {relative_path}")

    return len(blocks), new_files, "\n".join(fingerprints)


def scrape_all_solutions(
    username: str,
    session: requests.Session,
    output_dir: Path,
    completed_count: Optional[int],
) -> tuple[int, int]:
    output_dir.mkdir(parents=True, exist_ok=True)
    total_seen = 0
    total_new = 0
    previous_fingerprint = ""

    for page in range(MAX_SOLUTION_PAGES):
        print(f"\n[Codewars] Processing page {page + 1}...")
        seen, new_files, fingerprint = process_page(
            session, username, page, output_dir
        )

        if seen == 0:
            if page == 0 and completed_count not in (0, None):
                raise SyncError(
                    "This account has completed kata, but no solution HTML was found. "
                    "Codewars may have changed its page structure or denied session access."
                )
            if page == 0 and completed_count is None:
                raise SyncError(
                    "No solutions were found on the first page, and the API could not "
                    "verify the account. Stopped to prevent an incomplete synchronization."
                )
            break

        if fingerprint == previous_fingerprint:
            raise SyncError(
                "Codewars returned the same solutions page again. Stopped to prevent "
                "an infinite loop and an incorrect synchronization."
            )

        previous_fingerprint = fingerprint
        total_seen += seen
        total_new += new_files
    else:
        raise SyncError(f"Reached the safety limit of {MAX_SOLUTION_PAGES} pages.")

    return total_seen, total_new


def _run_git(
    arguments: list[str], cwd: Path, check: bool = True
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise SyncError(f"Git command failed: git {' '.join(arguments)}\n{detail}")
    return result


def push_to_github(output_dir: Path) -> None:
    """Commit and push solution changes without rewriting remote history."""
    print("\n[Git] Starting synchronization...")
    if shutil.which("git") is None:
        raise SyncError("Git was not found. Install Git and reopen your terminal.")

    if not (output_dir / ".git").exists():
        print("  Initializing a new Git repository...")
        _run_git(["init"], output_dir)
        _run_git(["branch", "-M", "main"], output_dir)

    remotes = set(_run_git(["remote"], output_dir).stdout.splitlines())
    if "origin" not in remotes:
        print("  No GitHub repository is linked to this solutions folder yet.")
        repo_url = input(
            "-> GitHub repository URL (e.g. https://github.com/username/repository.git): "
        ).strip()
        if not repo_url:
            print("  No repository URL provided; files have been saved locally only.")
            return
        _run_git(["remote", "add", "origin", repo_url], output_dir)

    _run_git(["add", "--all"], output_dir)
    if not _run_git(["status", "--porcelain"], output_dir).stdout.strip():
        print("  No new changes to push.")
        return

    _run_git(["commit", "-m", "Sync Codewars solutions"], output_dir)
    print("  Pushing changes to GitHub...")
    try:
        _run_git(["push", "-u", "origin", "main"], output_dir)
    except SyncError as exc:
        raise SyncError(
            f"{exc}\nIf the remote repository is not empty, its history may need "
            "to be merged safely first. The --force option was not used."
        ) from exc
    print("  Solutions successfully pushed to GitHub.")


def main() -> int:
    os.system("cls" if os.name == "nt" else "clear")
    print("=" * 54)
    print("          Codewars Solutions Sync Tool v2.0")
    print("=" * 54)

    try:
        username = normalize_username(input("\n-> Enter your Codewars username: "))
        completed_count = get_completed_count(username)
        if completed_count is not None:
            print(f"[Codewars] Account verified: {completed_count} completed kata.")

        with create_authenticated_session(username) as session:
            total_seen, total_new = scrape_all_solutions(
                username, session, OUTPUT_DIR, completed_count
            )

        print(
            f"\n[Result] Processed {total_seen} solutions; "
            f"created {total_new} new files."
        )
        push_to_github(OUTPUT_DIR)
        return 0
    except KeyboardInterrupt:
        print("\n[Cancelled] Operation interrupted by the user.")
        return 130
    except SyncError as exc:
        print(f"\n[ERROR] {exc}")
        return 1
    except Exception as exc:
        print(f"\n[UNEXPECTED ERROR] {type(exc).__name__}: {exc}")
        print("Please report this error output to the project maintainer.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
