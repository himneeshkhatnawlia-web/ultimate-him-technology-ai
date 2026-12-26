
import os
import logging

from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from groq import Groq

app = Flask(__name__)
CORS(app)

logging.basicConfig(level=logging.INFO)

api_key = os.environ.get("GROQ_API_KEY")
client = Groq(api_key=api_key) if api_key else None


@app.route("/", methods=["GET"])
def home():
    return render_template("index.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "name": "ULTIMATE HIM TECHNOLOGY OF AI",
        "status": "online",
        "ai_configured": client is not None
    })


@app.route("/chat", methods=["POST"])
def chat():
    if not client:
        return jsonify({
            "error": "AI API key is not configured."
        }), 503

    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()

    if not message:
        return jsonify({
            "error": "Please enter a message."
        }), 400

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are ULTIMATE HIM TECHNOLOGY OF AI, "
                        "a helpful, friendly and intelligent AI assistant. "
                        "Give clear and useful answers. "
                        "Reply in the same language as the user."
                    )
                },
                {
                    "role": "user",
                    "content": message
                }
            ],
            temperature=0.7,
            max_tokens=1024
        )

        reply = response.choices[0].message.content

        return jsonify({
            "reply": reply
        })

    except Exception:
        app.logger.exception("Groq API error")

        return jsonify({
            "error": "AI service is temporarily unavailable. Please try again."
        }), 503


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
