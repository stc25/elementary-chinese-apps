"""Database tables. Only accounts and progress are stored: learners' answers, chat transcripts and
pasted texts are never saved (they exist only for the current request or browser session)."""

from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def now():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    display_name = db.Column(db.String(100), nullable=False)
    # Local accounts have a password hash. Accounts from single sign-on have auth_provider and
    # external_id (the identity provider's id for the person) instead.
    password_hash = db.Column(db.String(255))
    auth_provider = db.Column(db.String(30), nullable=False, default="local")
    external_id = db.Column(db.String(255), index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=now)
    last_login = db.Column(db.DateTime(timezone=True))

    progress = db.relationship("Progress", backref="user", cascade="all, delete-orphan")
    reviews = db.relationship("WordReview", backref="user", cascade="all, delete-orphan")
    speeds = db.relationship("ReadingSpeed", backref="user", cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return bool(self.password_hash) and check_password_hash(self.password_hash, password)


class Progress(db.Model):
    """One row per learner per completed item (an exercise, a writing task, a role-play…).
    item_id is the content id from the unit's YAML files."""
    __table_args__ = (db.UniqueConstraint("user_id", "unit", "item_id"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    unit = db.Column(db.Integer, nullable=False)
    item_id = db.Column(db.String(100), nullable=False)
    score = db.Column(db.Float)            # 0–1, or empty for items that aren't scored
    attempts = db.Column(db.Integer, default=1)
    updated_at = db.Column(db.DateTime(timezone=True), default=now, onupdate=now)


class WordReview(db.Model):
    """Spaced-repetition state for one word a learner is studying (see app/srs.py).
    `word` is the word itself, as in the unit's vocab.yaml; each word is new in one unit only."""
    __table_args__ = (db.UniqueConstraint("user_id", "word"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    unit = db.Column(db.Integer, nullable=False)
    word = db.Column(db.String(50), nullable=False)
    reps = db.Column(db.Integer, nullable=False, default=0)       # successful reviews in a row
    interval = db.Column(db.Integer, nullable=False, default=0)   # days
    ease = db.Column(db.Float, nullable=False, default=2.5)
    lapses = db.Column(db.Integer, nullable=False, default=0)     # times forgotten
    due = db.Column(db.Date, nullable=False, index=True)
    first_seen = db.Column(db.Date, nullable=False)
    last_review = db.Column(db.DateTime(timezone=True), default=now, onupdate=now)


class ReadingSpeed(db.Model):
    """The learner's latest reading time for a timed text: only the time and the speed are kept."""
    __table_args__ = (db.UniqueConstraint("user_id", "unit", "text_id"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    unit = db.Column(db.Integer, nullable=False)
    text_id = db.Column(db.String(100), nullable=False)
    chars = db.Column(db.Integer, nullable=False)       # Chinese characters in the text
    seconds = db.Column(db.Integer, nullable=False)
    cpm = db.Column(db.Integer, nullable=False)         # characters per minute
    updated_at = db.Column(db.DateTime(timezone=True), default=now, onupdate=now)


class AllowedLogin(db.Model):
    """Optional sign-in allowlist, used only when SSO_REQUIRE_ALLOWLIST is on. `identifier` is lower-case:
    an email (abc123@cam.ac.uk), a bare CRSid (abc123, meaning abc123@cam.ac.uk) or a whole domain
    (@ling.cam.ac.uk, that exact domain and not its sub-domains). Managed with `flask allow`."""
    id = db.Column(db.Integer, primary_key=True)
    identifier = db.Column(db.String(255), unique=True, nullable=False)
    note = db.Column(db.String(200), nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=now)

    @classmethod
    def matches(cls, email):
        email = (email or "").strip().lower()
        local, _, domain = email.rpartition("@")
        keys = {email, "@" + domain}
        if domain == "cam.ac.uk":
            keys.add(local)
        return cls.query.filter(cls.identifier.in_(keys)).first() is not None
