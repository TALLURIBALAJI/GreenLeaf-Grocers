"""Registration request model for admin-approved public sign-ups."""

from datetime import datetime, timezone

from sqlalchemy import CheckConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from models import db


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class RegistrationRequest(db.Model):
    __tablename__ = "registration_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_reg_req_valid_status"),
        CheckConstraint("requested_role = 'cashier'", name="ck_reg_req_cashier_only"),
    )

    request_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    full_name = db.Column(db.String(120), nullable=False)
    username = db.Column(db.String(80), nullable=False, index=True)
    email = db.Column(db.String(120), nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    requested_role = db.Column(db.String(20), nullable=False, default="cashier")
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    reviewed_by = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    reviewer = db.relationship("User", foreign_keys=[reviewed_by])

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<RegistrationRequest {self.username} ({self.status})>"
