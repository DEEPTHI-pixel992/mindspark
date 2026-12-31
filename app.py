"""MindSpark - a free AI study assistant (Flask + Google Gemini).

Run locally:
    python app.py
Then open http://127.0.0.1:5000
"""
import io
import os
import random
import re
import smtplib
import uuid
from datetime import datetime, timedelta
from email.mime.text import MIMEText

import markupsafe
from flask import (
    Flask, render_template, request, redirect, url_for, flash, jsonify,
    send_from_directory, send_file, abort, Response, session,
)
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename

from config import Config
from extensions import db, login_manager
from models import User, Chat, Message, Quiz, QuizQuestion, PasswordReset
from ai import tutor_reply, generate_quiz, fetch_link_text, AIError
from exporters import (
    chat_to_pdf, chat_to_docx, chat_to_xlsx,
    quiz_to_pdf, quiz_to_docx, quiz_to_xlsx,
)

# format -> (builder, mime type, file extension)
EXPORTERS = {
    "pdf": (chat_to_pdf, "application/pdf", ".pdf"),
    "docx": (
        chat_to_docx,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "xlsx": (
        chat_to_xlsx,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
}
QUIZ_EXPORTERS = {
    "pdf": (quiz_to_pdf, "application/pdf", ".pdf"),
    "docx": (
        quiz_to_docx,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "xlsx": (
        quiz_to_xlsx,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
}


def _download_name(title: str, ext: str) -> str:
    """Turn a chat/quiz title into a safe filename."""
    clean = re.sub(r"[^A-Za-z0-9 _-]", "", title or "mindspark").strip()
    clean = re.sub(r"\s+", "_", clean)[:60] or "mindspark"
    return f"{clean}{ext}"


def markdown_lite(text) -> markupsafe.Markup:
    """Very small markdown renderer for AI replies (bold, code, bullet lists)."""
    html = str(markupsafe.escape(text or ""))
    html = re.sub(r"`([^`]+)`", r"<code>\1</code>", html)
    html = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"(^|\s)\*([^*\n]+)\*(?=\s|$)", r"\1<em>\2</em>", html)
    out, in_list = [], False
    for line in html.split("\n"):
        match = re.match(r"^\s*[-*]\s+(.*)$", line)
        if match:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{match.group(1)}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(line + "<br>")
    if in_list:
        out.append("</ul>")
    return markupsafe.Markup("".join(out))


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    app.jinja_env.filters["fmt"] = markdown_lite

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    with app.app_context():
        db.create_all()

    register_routes(app)
    return app


# ----------------------------------------------------------------- helpers
def _own_chat(chat_id: int) -> Chat:
    """Fetch a chat, but only if it belongs to the logged-in user."""
    chat = db.session.get(Chat, chat_id)
    if not chat or chat.user_id != current_user.id:
        abort(404)
    return chat


def _save_image(file_storage):
    """Save an uploaded image and return its stored filename."""
    if not file_storage or not file_storage.filename:
        return None
    if file_storage.mimetype not in Config.ALLOWED_IMAGE_TYPES:
        return None
    ext = os.path.splitext(secure_filename(file_storage.filename))[1].lower() or ".png"
    name = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(Config.UPLOAD_FOLDER, name)
    file_storage.save(path)
    return name


def _own_quiz(quiz_id: int) -> Quiz:
    """Fetch a quiz, but only if it belongs to the logged-in user."""
    quiz = db.session.get(Quiz, quiz_id)
    if not quiz or quiz.user_id != current_user.id:
        abort(404)
    return quiz


def _send_reset_code(to_email: str, code: str) -> None:
    """Email a one-time password-reset code using the SMTP settings in .env."""
    body = (
        "Hi,\n\n"
        "Your MindSpark password-reset code is:\n\n"
        f"    {code}\n\n"
        "Type it on the reset page to choose a new password. "
        "The code expires in 15 minutes.\n\n"
        "If you did not ask for this, you can safely ignore this email.\n\n"
        "- MindSpark"
    )
    message = MIMEText(body)
    message["Subject"] = "Your MindSpark password reset code"
    message["From"] = f"MindSpark <{Config.MAIL_USERNAME}>"
    message["To"] = to_email

    with smtplib.SMTP(Config.MAIL_SERVER, Config.MAIL_PORT, timeout=20) as server:
        if Config.MAIL_USE_TLS:
            server.starttls()
        # Gmail app passwords are shown in groups of 4; the spaces are not part of it.
        server.login(Config.MAIL_USERNAME, Config.MAIL_PASSWORD.replace(" ", ""))
        server.send_message(message)


def register_routes(app: Flask) -> None:

    @app.context_processor
    def inject_globals():
        return {"app_name": app.config["APP_NAME"]}

    # ---------------------------------------------------------- public
    @app.route("/")
    def index():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return render_template("landing.html")

    @app.route("/robots.txt")
    def robots():
        """Tell search engines what to crawl and where the sitemap is."""
        body = f"User-agent: *\nAllow: /\nSitemap: {url_for('sitemap', _external=True)}\n"
        return Response(body, mimetype="text/plain")

    @app.route("/sitemap.xml")
    def sitemap():
        """List the public pages so Google can index them."""
        root = url_for("index", _external=True).rstrip("/")
        pages = [url_for("index"), url_for("login"), url_for("register")]
        urls = "".join(f"<url><loc>{root}{p}</loc></url>" for p in pages)
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"{urls}</urlset>"
        )
        return Response(xml, mimetype="application/xml")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""

            if not name or not email or not password:
                flash("Please fill in every field.", "error")
            elif len(password) < 6:
                flash("Password must be at least 6 characters.", "error")
            elif User.query.filter_by(email=email).first():
                flash("That email is already registered. Try logging in.", "error")
            else:
                user = User(name=name, email=email)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                login_user(user)
                flash(f"Welcome, {name}!", "success")
                return redirect(url_for("dashboard"))
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            user = User.query.filter_by(email=email).first()
            if user and user.check_password(password):
                login_user(user)
                return redirect(url_for("dashboard"))
            flash("Wrong email or password.", "error")
        return render_template("login.html")

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("index"))

    # ---------------------------------------------------------- password reset
    @app.route("/forgot", methods=["GET", "POST"])
    def forgot_password():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            user = User.query.filter_by(email=email).first()
            if not user:
                flash("No account found with that email.", "error")
            else:
                code = f"{random.randint(0, 999999):06d}"
                db.session.add(PasswordReset(
                    user_id=user.id,
                    code=code,
                    expires_at=datetime.utcnow() + timedelta(minutes=15),
                ))
                db.session.commit()
                try:
                    _send_reset_code(user.email, code)
                except Exception as exc:  # show the reason so setup issues are obvious
                    flash(f"Could not send the email. ({exc})", "error")
                else:
                    session["reset_email"] = user.email
                    flash("We emailed you a 6-digit code. It expires in 15 minutes.", "success")
                    return redirect(url_for("reset_password"))
        return render_template("forgot.html")

    @app.route("/reset", methods=["GET", "POST"])
    def reset_password():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        email = session.get("reset_email", "")
        if request.method == "POST":
            email = (request.form.get("email") or email).strip().lower()
            code = (request.form.get("code") or "").strip()
            password = request.form.get("password") or ""
            user = User.query.filter_by(email=email).first()
            reset = (
                PasswordReset.query
                .filter_by(user_id=user.id, code=code, used=False)
                .order_by(PasswordReset.id.desc())
                .first()
                if user else None
            )
            if not user or not reset:
                flash("That code is not correct.", "error")
            elif reset.expires_at < datetime.utcnow():
                flash("That code has expired. Please request a new one.", "error")
            elif len(password) < 6:
                flash("Password must be at least 6 characters.", "error")
            else:
                user.set_password(password)
                reset.used = True
                db.session.commit()
                session.pop("reset_email", None)
                flash("Your password was changed. Please log in.", "success")
                return redirect(url_for("login"))
        return render_template("reset.html", email=email)

    # ---------------------------------------------------------- dashboard
    @app.route("/dashboard")
    @login_required
    def dashboard():
        return render_template("dashboard.html")

    # ---------------------------------------------------------- images
    @app.route("/uploads/<path:filename>")
    @login_required
    def uploaded_file(filename):
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    # ---------------------------------------------------------- chat
    @app.route("/chat/new", methods=["GET", "POST"])
    @login_required
    def new_chat():
        chat = Chat(user_id=current_user.id, title="New chat")
        db.session.add(chat)
        db.session.commit()
        return redirect(url_for("chat_view", chat_id=chat.id))

    @app.route("/chat/<int:chat_id>")
    @login_required
    def chat_view(chat_id):
        chat = _own_chat(chat_id)
        return render_template("chat.html", chat=chat)

    @app.route("/chat/<int:chat_id>/message", methods=["POST"])
    @login_required
    def chat_message(chat_id):
        chat = _own_chat(chat_id)

        text = (request.form.get("text") or "").strip()
        link = (request.form.get("link") or "").strip()
        image_file = request.files.get("image")

        if not text and not link and not (image_file and image_file.filename):
            return jsonify({"ok": False, "error": "Type a question or attach an image/link."})

        image_name = _save_image(image_file)

        # read the uploaded image so we can send it to the model
        image_bytes = image_mime = None
        if image_name:
            with open(os.path.join(app.config["UPLOAD_FOLDER"], image_name), "rb") as fh:
                image_bytes = fh.read()
            image_mime = image_file.mimetype

        page_text = None
        link_error = None
        if link:
            try:
                page_text = fetch_link_text(link)
            except AIError as exc:
                link_error = str(exc)

        # rebuild the conversation so far from stored messages
        history = [
            {"role": m.role, "content": m.content}
            for m in chat.messages
            if m.content
        ]

        try:
            reply = tutor_reply(
                history,
                text or ("Please help me with this." if (image_name or link) else ""),
                image_bytes=image_bytes,
                image_mime=image_mime,
                page_text=page_text,
            )
        except AIError as exc:
            db.session.rollback()
            return jsonify({"ok": False, "error": str(exc)})

        # persist the student's turn and the tutor's reply
        user_msg = Message(
            chat_id=chat.id, role="user",
            content=text or ("[shared a link]" if link else "[shared an image]"),
            image_path=image_name, link_url=link or None,
        )
        db.session.add(user_msg)

        note = ""
        if link_error:
            note = f"\n\n_(Note: I could not read that link - {link_error})_"
        bot_msg = Message(chat_id=chat.id, role="assistant", content=reply + note)
        db.session.add(bot_msg)

        # auto-title the chat from the first message
        if chat.title in (None, "", "New chat"):
            seed = text or link or "Study session"
            chat.title = seed[:80]

        db.session.commit()

        return jsonify({
            "ok": True,
            "reply": reply + note,
            "image_url": url_for("uploaded_file", filename=image_name) if image_name else None,
            "title": chat.title,
        })

    @app.route("/chat/<int:chat_id>/export/<fmt>")
    @login_required
    def export_chat(chat_id, fmt):
        chat = _own_chat(chat_id)
        builder, mime, ext = EXPORTERS.get(fmt, (None, None, None))
        if not builder:
            abort(404)
        data = builder(chat)
        return send_file(
            io.BytesIO(data),
            mimetype=mime,
            as_attachment=True,
            download_name=_download_name(chat.title, ext),
        )

    # ---------------------------------------------------------- quiz
    @app.route("/quiz", methods=["GET", "POST"])
    @login_required
    def quiz_list():
        if request.method == "POST":
            topic = (request.form.get("topic") or "").strip()
            difficulty = (request.form.get("difficulty") or "medium").strip().lower()
            try:
                count = int(request.form.get("num_questions") or 5)
            except ValueError:
                count = 5
            count = max(1, min(count, 15))

            if difficulty not in ("easy", "medium", "hard"):
                difficulty = "medium"

            if not topic:
                flash("Please enter a topic for the quiz.", "error")
            else:
                try:
                    items = generate_quiz(topic, count, difficulty)
                except AIError as exc:
                    flash(str(exc), "error")
                else:
                    quiz = Quiz(user_id=current_user.id, topic=topic, difficulty=difficulty)
                    db.session.add(quiz)
                    db.session.flush()
                    for item in items:
                        db.session.add(
                            QuizQuestion(
                                quiz_id=quiz.id,
                                prompt=item["question"],
                                options=item["options"],
                                correct_index=item["answer_index"],
                                explanation=item.get("explanation", ""),
                            )
                        )
                    db.session.commit()
                    return redirect(url_for("take_quiz", quiz_id=quiz.id))

        quizzes = (
            Quiz.query.filter_by(user_id=current_user.id)
            .order_by(Quiz.created_at.desc())
            .all()
        )
        return render_template("quiz_list.html", quizzes=quizzes)

    @app.route("/quiz/<int:quiz_id>")
    @login_required
    def take_quiz(quiz_id):
        quiz = _own_quiz(quiz_id)
        return render_template("quiz.html", quiz=quiz)

    @app.route("/quiz/<int:quiz_id>/submit", methods=["POST"])
    @login_required
    def submit_quiz(quiz_id):
        quiz = _own_quiz(quiz_id)
        for question in quiz.questions:
            raw = request.form.get(f"q{question.id}")
            if raw is None:
                continue
            try:
                question.chosen_index = int(raw)
            except ValueError:
                continue
        db.session.commit()
        return redirect(url_for("quiz_result", quiz_id=quiz.id))

    @app.route("/quiz/<int:quiz_id>/result")
    @login_required
    def quiz_result(quiz_id):
        quiz = _own_quiz(quiz_id)
        return render_template("quiz_result.html", quiz=quiz)

    @app.route("/quiz/<int:quiz_id>/delete", methods=["POST"])
    @login_required
    def delete_quiz(quiz_id):
        quiz = _own_quiz(quiz_id)
        db.session.delete(quiz)
        db.session.commit()
        flash("Quiz deleted.", "success")
        return redirect(url_for("quiz_list"))

    @app.route("/quiz/<int:quiz_id>/export/<fmt>")
    @login_required
    def export_quiz(quiz_id, fmt):
        quiz = _own_quiz(quiz_id)
        builder, mime, ext = QUIZ_EXPORTERS.get(fmt, (None, None, None))
        if not builder:
            abort(404)
        data = builder(quiz)
        return send_file(
            io.BytesIO(data),
            mimetype=mime,
            as_attachment=True,
            download_name=_download_name(quiz.topic, ext),
        )

    # ---------------------------------------------------------- history
    @app.route("/history")
    @login_required
    def history():
        chats = (
            Chat.query.filter_by(user_id=current_user.id)
            .order_by(Chat.updated_at.desc())
            .all()
        )
        quizzes = (
            Quiz.query.filter_by(user_id=current_user.id)
            .order_by(Quiz.created_at.desc())
            .all()
        )
        return render_template("history.html", chats=chats, quizzes=quizzes)

    # ---------------------------------------------------------- errors
    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="Page not found"), 404

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        return render_template("error.html", code=500, message="Something went wrong"), 500


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
