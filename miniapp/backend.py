"""Standalone backend for the Telegram Mini App (history, checks, progress)."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sqlite3
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv


def verify_init_data(init_data: str, bot_token: str) -> dict[str, Any] | None:
    """Verify the Telegram WebApp initData HMAC-SHA256 signature; no token means no trust."""
    if not init_data or not bot_token:
        return None
    params = {k: v[0] for k, v in parse_qs(init_data, keep_blank_values=True).items()}
    received_hash = params.pop("hash", None)
    if not received_hash:
        return None
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    computed_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(computed_hash, received_hash):
        return None
    user_raw = params.get("user")
    if not user_raw:
        return None
    try:
        user_obj = json.loads(user_raw)
        return user_obj if isinstance(user_obj, dict) else None
    except json.JSONDecodeError:
        return None


def _ensure_history_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            section TEXT NOT NULL,
            correct INTEGER,
            total INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS miniapp_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            exercise_id TEXT NOT NULL,
            section TEXT NOT NULL,
            title TEXT NOT NULL,
            user_answers_json TEXT NOT NULL,
            details_json TEXT NOT NULL,
            correct INTEGER,
            total INTEGER,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def _load_exercises(dataset_dir: Path) -> list[dict[str, Any]]:
    exercises: list[dict[str, Any]] = []
    if not dataset_dir.exists():
        return exercises
    for path in sorted(dataset_dir.rglob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        section = str(raw.get("section") or path.parent.name or "reading").lower()
        if section not in {"reading", "listening", "writing"}:
            section = "reading"
        questions_raw = raw.get("questions") or []
        questions: list[dict[str, Any]] = []
        if isinstance(questions_raw, list):
            for idx, q in enumerate(questions_raw, start=1):
                if not isinstance(q, dict):
                    continue
                prompt = str(q.get("question") or q.get("prompt") or f"Question {idx}")
                ans_raw = q.get("answer") if "answer" in q else q.get("correct_answer")
                answers: list[str] = []
                if isinstance(ans_raw, list):
                    answers = [str(a) for a in ans_raw]
                elif ans_raw is not None:
                    answers = [str(ans_raw)]
                opts_raw = q.get("options") or []
                options = [str(o) for o in opts_raw] if isinstance(opts_raw, list) else []
                questions.append(
                    {
                        "number": idx,
                        "prompt": prompt,
                        "options": options,
                        "answers": answers,
                    }
                )
        rel_id = str(path.relative_to(dataset_dir)).replace("\\", "/")
        exercises.append(
            {
                "exercise_id": str(raw.get("id") or rel_id),
                "section": section,
                "title": str(raw.get("title") or path.stem),
                "instructions": str(raw.get("instructions") or ""),
                "content": str(
                    raw.get("passage") or raw.get("transcript") or raw.get("content") or ""
                ),
                "questions": questions,
                "has_answers": any(bool(q["answers"]) for q in questions),
            }
        )
    return exercises


def _grade_answers(
    exercise: dict[str, Any], user_answers: list[str]
) -> tuple[int | None, int | None, list[dict[str, Any]]]:
    questions = exercise.get("questions") or []
    gradable = [q for q in questions if q.get("answers")]
    if not gradable:
        return None, None, []
    details: list[dict[str, Any]] = []
    correct_count = 0
    for idx, q in enumerate(gradable):
        actual_raw = user_answers[idx].strip() if idx < len(user_answers) else ""
        actual_norm = actual_raw.casefold()
        expected_list = [str(a) for a in q["answers"]]
        expected_norm = {a.strip().casefold() for a in expected_list}
        is_ok = bool(actual_norm) and actual_norm in expected_norm
        if is_ok:
            correct_count += 1
        details.append(
            {
                "number": q.get("number", idx + 1),
                "prompt": q.get("prompt", ""),
                "user_answer": actual_raw,
                "expected": expected_list,
                "is_correct": is_ok,
            }
        )
    return correct_count, len(gradable), details


def create_handler(
    web_dir: Path,
    db_path: Path,
    dataset_dir: Path,
    bot_token: str = "",
    allow_dev_user: bool = False,
) -> type[BaseHTTPRequestHandler]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        _ensure_history_table(conn)

    class MiniAppHandler(BaseHTTPRequestHandler):
        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Telegram-Init-Data")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, file_path: Path) -> None:
            if not file_path.exists() or not file_path.is_file():
                self._send_json({"error": "Not found"}, status=404)
                return
            suffix = file_path.suffix.lower()
            mime = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8",
            }.get(suffix, "application/octet-stream")
            data = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _resolve_user_id(self, query_params: dict[str, list[str]]) -> int:
            init_data = self.headers.get("X-Telegram-Init-Data", "")
            verified = verify_init_data(init_data, bot_token)
            if verified and "id" in verified:
                return int(verified["id"])
            if allow_dev_user:
                raw_uid = (query_params.get("user_id") or ["0"])[0]
                try:
                    return int(raw_uid)
                except ValueError:
                    return 0
            return 0

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Telegram-Init-Data")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            user_id = self._resolve_user_id(qs)

            if parsed.path in {"/", "/index.html"}:
                self._send_file(web_dir / "index.html")
                return
            if parsed.path == "/app.js":
                self._send_file(web_dir / "app.js")
                return
            if parsed.path == "/styles.css":
                self._send_file(web_dir / "styles.css")
                return

            if parsed.path == "/api/exercises":
                section = (qs.get("section") or [""])[0].lower()
                items = _load_exercises(dataset_dir)
                if section in {"reading", "listening", "writing"}:
                    items = [e for e in items if e["section"] == section]
                self._send_json({"exercises": items})
                return

            if parsed.path == "/api/progress":
                with sqlite3.connect(db_path) as conn:
                    rows = conn.execute(
                        """
                        SELECT section, COUNT(*), COALESCE(SUM(correct), 0), COALESCE(SUM(total), 0)
                        FROM attempts
                        WHERE user_id = ?
                        GROUP BY section
                        """,
                        (user_id,),
                    ).fetchall()
                summary = {
                    str(r[0]): {
                        "attempts": int(r[1]),
                        "correct": int(r[2]),
                        "total": int(r[3]),
                    }
                    for r in rows
                }
                for sec in ("reading", "listening", "writing"):
                    summary.setdefault(sec, {"attempts": 0, "correct": 0, "total": 0})
                self._send_json({"user_id": user_id, "summary": summary})
                return

            if parsed.path == "/api/history":
                limit_raw = (qs.get("limit") or ["50"])[0]
                try:
                    limit = max(1, min(200, int(limit_raw)))
                except ValueError:
                    limit = 50
                with sqlite3.connect(db_path) as conn:
                    rows = conn.execute(
                        """
                        SELECT id, exercise_id, section, title, user_answers_json,
                               details_json, correct, total, created_at
                        FROM miniapp_submissions
                        WHERE user_id = ?
                        ORDER BY id DESC
                        LIMIT ?
                        """,
                        (user_id, limit),
                    ).fetchall()
                items = [
                    {
                        "id": r[0],
                        "exercise_id": r[1],
                        "section": r[2],
                        "title": r[3],
                        "user_answers": json.loads(r[4]),
                        "details": json.loads(r[5]),
                        "correct": r[6],
                        "total": r[7],
                        "created_at": r[8],
                    }
                    for r in rows
                ]
                self._send_json({"items": items})
                return

            self._send_json({"error": "Not found"}, status=404)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != "/api/submit":
                self._send_json({"error": "Not found"}, status=404)
                return

            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except json.JSONDecodeError:
                self._send_json({"error": "Invalid JSON"}, status=400)
                return

            qs = parse_qs(parsed.query)
            user_id = int(payload.get("user_id") or self._resolve_user_id(qs) or 0)
            exercise_id = str(payload.get("exercise_id") or "")
            answers = payload.get("answers") or []
            if not isinstance(answers, list):
                answers = []
            answers_str = [str(a) for a in answers]

            exercises = _load_exercises(dataset_dir)
            exercise = next((e for e in exercises if e["exercise_id"] == exercise_id), None)
            if exercise is None:
                self._send_json({"error": "Exercise not found"}, status=404)
                return

            correct, total, details = _grade_answers(exercise, answers_str)
            created_at = datetime.now(UTC).isoformat(timespec="seconds")

            with sqlite3.connect(db_path) as conn:
                _ensure_history_table(conn)
                conn.execute(
                    "INSERT INTO attempts(user_id, section, correct, total) VALUES (?, ?, ?, ?)",
                    (user_id, exercise["section"], correct, total),
                )
                cur = conn.execute(
                    """
                    INSERT INTO miniapp_submissions(
                        user_id, exercise_id, section, title,
                        user_answers_json, details_json, correct, total, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        exercise["exercise_id"],
                        exercise["section"],
                        exercise["title"],
                        json.dumps(answers_str, ensure_ascii=False),
                        json.dumps(details, ensure_ascii=False),
                        correct,
                        total,
                        created_at,
                    ),
                )
                submission_id = cur.lastrowid
                conn.commit()

            self._send_json(
                {
                    "id": submission_id,
                    "exercise_id": exercise["exercise_id"],
                    "section": exercise["section"],
                    "title": exercise["title"],
                    "correct": correct,
                    "total": total,
                    "details": details,
                    "created_at": created_at,
                },
                status=201,
            )

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return MiniAppHandler


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run Telegram Mini App standalone backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "progress.sqlite3",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "dataset",
    )
    parser.add_argument("--bot-token", default=os.getenv("TELEGRAM_BOT_TOKEN", ""))
    parser.add_argument(
        "--dev-user",
        action="store_true",
        help="allow ?user_id=... without Telegram signature (local debugging only)",
    )
    args = parser.parse_args()

    web_dir = Path(__file__).resolve().parent / "web"
    handler = create_handler(
        web_dir=web_dir,
        db_path=args.db,
        dataset_dir=args.dataset,
        bot_token=args.bot_token,
        allow_dev_user=args.dev_user,
    )
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Mini App server listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
