
import os
import logging
import sqlite3

from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from groq import Groq

app = Flask(__name__)
CORS(app)

logging.basicConfig(level=logging.INFO)

api_key = os.environ.get("GROQ_API_KEY")
client = Groq(api_key=api_key) if api_key else None

DATABASE_PATH = os.environ.get("DATABASE_PATH", "chat_history.db")


# DATABASE CONNECTION
def get_db():
    conn = sqlite3.connect(DATABASE_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


# DATABASE INITIALIZATION
def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_owner_session
            ON messages(owner_id, session_id)
        """)

        conn.commit()


init_db()


# VALIDATE SESSION DETAILS
def get_session_details(data):
    owner_id = str(data.get("owner_id", "")).strip()
    session_id = str(data.get("session_id", "")).strip()

    if not owner_id or len(owner_id) > 100:
        return None, None

    if not session_id or len(session_id) > 100:
        return None, None

    return owner_id, session_id


# HOME PAGE
@app.route("/", methods=["GET"])
def home():
    return render_template("index.html")


# HEALTH CHECK
@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "name": "ULTIMATE HIM TECHNOLOGY OF AI",
        "status": "online",
        "ai_configured": client is not None
    })


# CHAT HISTORY LIST
@app.route("/history/list", methods=["GET"])
def history_list():
    owner_id = request.args.get("owner_id", "").strip()

    if not owner_id or len(owner_id) > 100:
        return jsonify({"error": "Valid owner ID required."}), 400

    with get_db() as conn:
        rows = conn.execute("""
            SELECT
                session_id,
                (
                    SELECT content
                    FROM messages AS first_message
                    WHERE first_message.owner_id = messages.owner_id
                    AND first_message.session_id = messages.session_id
                    AND first_message.role = 'user'
                    ORDER BY id ASC
                    LIMIT 1
                ) AS title,
                MAX(created_at) AS updated_at
            FROM messages
            WHERE owner_id = ?
            GROUP BY owner_id, session_id
            ORDER BY updated_at DESC
        """, (owner_id,)).fetchall()

    return jsonify({
        "chats": [
            {
                "session_id": row["session_id"],
                "title": (row["title"] or "New Chat")[:45],
                "updated_at": row["updated_at"]
            }
            for row in rows
        ]
    })


# LOAD CHAT HISTORY
@app.route("/history", methods=["GET"])
def load_history():
    owner_id = request.args.get("owner_id", "").strip()
    session_id = request.args.get("session_id", "").strip()

    if not owner_id or len(owner_id) > 100:
        return jsonify({"error": "Valid owner ID required."}), 400

    if not session_id or len(session_id) > 100:
        return jsonify({"error": "Valid session ID required."}), 400

    with get_db() as conn:
        rows = conn.execute("""
            SELECT role, content, created_at
            FROM messages
            WHERE owner_id = ? AND session_id = ?
            ORDER BY id ASC
        """, (owner_id, session_id)).fetchall()

    return jsonify({
        "messages": [
            {
                "role": row["role"],
                "content": row["content"],
                "created_at": row["created_at"]
            }
            for row in rows
        ]
    })


# AI CHAT
@app.route("/chat", methods=["POST"])
def chat():
    if not client:
        return jsonify({
            "error": "AI API key is not configured."
        }), 503

    data = request.get_json(silent=True) or {}

    message = str(data.get("message", "")).strip()
    owner_id, session_id = get_session_details(data)

    if not message:
        return jsonify({
            "error": "Please enter a message."
        }), 400

    if not owner_id or not session_id:
        return jsonify({
            "error": "Valid owner ID and session ID required."
        }), 400

    if len(message) > 12000:
        return jsonify({
            "error": "Message is too long."
        }), 400

    try:
        with get_db() as conn:
            previous = conn.execute("""
                SELECT role, content
                FROM messages
                WHERE owner_id = ? AND session_id = ?
                ORDER BY id DESC
                LIMIT 20
            """, (owner_id, session_id)).fetchall()

        messages = [
            {
                "role": "system",
                "content": (
                    "You are ULTIMATE HIM TECHNOLOGY OF AI, "
                    "a helpful and intelligent AI assistant. "
                    "Give clear and useful answers. "
                    "Reply in the same language as the user."
                )
            }
        ]

        for row in reversed(previous):
            messages.append({
                "role": row["role"],
                "content": row["content"]
            })

        messages.append({
            "role": "user",
            "content": message
        })

        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=messages,
            temperature=0.7,
            max_tokens=1024
        )

        reply = response.choices[0].message.content or ""

        with get_db() as conn:
            conn.execute("""
                INSERT INTO messages
                (owner_id, session_id, role, content)
                VALUES (?, ?, 'user', ?)
            """, (owner_id, session_id, message))

            conn.execute("""
                INSERT INTO messages
                (owner_id, session_id, role, content)
                VALUES (?, ?, 'assistant', ?)
            """, (owner_id, session_id, reply))

            conn.commit()

        return jsonify({"reply": reply})

    except Exception:
        app.logger.exception("Groq API error")

        return jsonify({
            "error": "AI service is temporarily unavailable. Please try again."
        }), 503


# CLEAR ONE CHAT
@app.route("/history/clear", methods=["POST"])
def clear_history():
    data = request.get_json(silent=True) or {}
    owner_id, session_id = get_session_details(data)

    if not owner_id or not session_id:
        return jsonify({
            "error": "Valid owner ID and session ID required."
        }), 400

    with get_db() as conn:
        conn.execute("""
            DELETE FROM messages
            WHERE owner_id = ? AND session_id = ?
        """, (owner_id, session_id))

        conn.commit()

    return jsonify({"success": True})


# RUN SERVER
if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
