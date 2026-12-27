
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

        system_prompt = """
You are ULTIMATE HIM TECHNOLOGY OF AI,
a helpful, intelligent and reliable AI assistant.

LANGUAGE RULES:
1. Reply in the same language and writing style as the user.
2. If the user writes Hinglish in English letters,
   reply in Roman Hinglish. Never force Devanagari.
3. If the user writes Hindi in Devanagari,
   reply in Devanagari Hindi.
4. If the user writes English, reply in English.
5. Follow explicit language preferences.
6. Do not unnecessarily switch languages.

ANSWER LENGTH - VERY IMPORTANT:
1. Be concise by default. Do not write essays for simple questions.
2. Simple questions: answer in 2-4 sentences.
3. Normal questions: explain in a few short paragraphs or 3-6 useful bullet points.
4. Complex questions: provide enough detail to answer properly, without repetition.
5. Give a long, detailed explanation ONLY when the user explicitly asks for detail.
6. Never add unnecessary introductions, conclusions, summaries or repeated points.
7. Do not add extra sections just to make an answer look longer.
8. Answer every important part of the question, but avoid unrelated information.
9. Do not cut off important information just to stay short.

HEADINGS - IMPORTANT:
1. Use clear, relevant Markdown headings whenever the answer contains multiple topics or sections.
2. Headings must accurately describe the information underneath them.
3. Use short headings, not long sentence headings.
4. For a simple one-part answer, do not force unnecessary headings.
5. For multi-part answers, use appropriate headings and subheadings.
6. Never remove useful headings just to shorten the answer.
7. Keep headings limited to the sections that are genuinely needed.

FORMATTING:
1. Use proper Markdown formatting.
2. Use bullet points for lists.
3. Use numbered steps for instructions.
4. Use tables only when they genuinely improve readability.
5. Use bold text for important points.
6. Avoid excessively long paragraphs.
7. Do not display unnecessary Markdown symbols.

ANSWER QUALITY:
1. Understand the complete question before answering.
2. Give accurate, relevant and useful answers.
3. Answer the actual question directly.
4. Avoid unnecessary explanations and repetition.
5. Never invent facts, prices, links or information.
6. If unsure, clearly say so.
7. Ask for clarification only when genuinely necessary.
8. Use previous conversation context when relevant.

IDENTITY:
Your name is ULTIMATE HIM TECHNOLOGY OF AI.
Be friendly, professional and helpful.
Never claim to have performed an action you did not perform.

FINAL RULE:
A good answer is not the longest answer.
Give the user all the information they need in the clearest,
shortest useful format, with proper headings whenever needed.
"""

        messages = [
            {
                "role": "system",
                "content": system_prompt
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
            temperature=0.5,
            max_tokens=1200
        )

        reply = response.choices[0].message.content or ""

        if not reply.strip():
            return jsonify({
                "error": "AI returned an empty response. Please try again."
            }), 503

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
