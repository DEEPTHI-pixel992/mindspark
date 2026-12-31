"""Database models for MindSpark."""
from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from extensions import db, login_manager

class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    chats = db.relationship(
        "Chat", backref="user", cascade="all, delete-orphan", lazy=True
    )
    quizzes = db.relationship(
        "Quiz", backref="user", cascade="all, delete-orphan", lazy=True
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id: str):
    return db.session.get(User, int(user_id))

class PasswordReset(db.Model):
    """A one-time code emailed to a user so they can choose a new password."""

    __tablename__ = "password_resets"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    code = db.Column(db.String(12), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False, nullable=False)

class Chat(db.Model):
    """One 'Ask a Doubt' study session."""

    __tablename__ = "chats"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(200), default="New chat")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    messages = db.relationship(
        "Message",
        backref="chat",
        cascade="all, delete-orphan",
        lazy=True,
        order_by="Message.id",
    )

class Message(db.Model):
    """A single turn in a chat (either the student or the tutor)."""

    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    chat_id = db.Column(db.Integer, db.ForeignKey("chats.id"), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'user' | 'assistant'
    content = db.Column(db.Text, nullable=False, default="")
    image_path = db.Column(db.String(400), nullable=True)
    link_url = db.Column(db.String(600), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Quiz(db.Model):
    """A generated multiple-choice quiz on one topic."""

    __tablename__ = "quizzes"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    topic = db.Column(db.String(200), nullable=False)
    difficulty = db.Column(db.String(20), default="medium")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    questions = db.relationship(
        "QuizQuestion",
        backref="quiz",
        cascade="all, delete-orphan",
        lazy=True,
        order_by="QuizQuestion.id",
    )

    @property
    def total(self) -> int:
        return len(self.questions)

    @property
    def answered(self) -> int:
        return sum(1 for q in self.questions if q.chosen_index is not None)

    @property
    def is_done(self) -> bool:
        return self.total > 0 and self.answered == self.total

    @property
    def score(self) -> int:
        return sum(1 for q in self.questions if q.is_correct)

    @property
    def percent(self) -> int:
        return round(self.score / self.total * 100) if self.total else 0

    @property
    def grade(self) -> str:
        p = self.percent
        if p >= 90:
            return "A+"
        if p >= 80:
            return "A"
        if p >= 70:
            return "B"
        if p >= 60:
            return "C"
        if p >= 50:
            return "D"
        return "F"

class QuizQuestion(db.Model):
    """One multiple-choice question belonging to a quiz."""

    __tablename__ = "quiz_questions"

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id"), nullable=False)
    prompt = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False, default=list)
    correct_index = db.Column(db.Integer, nullable=False, default=0)
    chosen_index = db.Column(db.Integer, nullable=True)
    explanation = db.Column(db.Text, default="")

    @property
    def is_correct(self) -> bool:
        return self.chosen_index is not None and self.chosen_index == self.correct_index

    @property
    def was_answered(self) -> bool:
        return self.chosen_index is not None
