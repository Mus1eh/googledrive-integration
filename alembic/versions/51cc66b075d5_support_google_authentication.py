"""support google authentication

Revision ID: 51cc66b075d5
Revises: e5b8cebadcd8
Create Date: 2026-11-26 16:58:18.897185

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "51cc66b075d5"
down_revision: str | Sequence[str] | None = "e5b8cebadcd8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

oauth_purpose = postgresql.ENUM(
    "login",
    "connect",
    name="oauth_purpose",
    create_type=False,
)


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        "google_identities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "google_user_id",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "google_email",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("google_user_id"),
    )

    op.create_index(
        op.f("ix_google_identities_user_id"),
        "google_identities",
        ["user_id"],
        unique=False,
    )

    # Create PostgreSQL enum type.
    oauth_purpose.create(op.get_bind(), checkfirst=True)

    # Add purpose and backfill existing records.
    op.add_column(
        "oauth_states",
        sa.Column(
            "purpose",
            oauth_purpose,
            nullable=False,
            server_default=sa.text("'connect'"),
        ),
    )

    # Remove the temporary default.
    op.alter_column(
        "oauth_states",
        "purpose",
        existing_type=oauth_purpose,
        server_default=None,
    )

    # Allow unauthenticated Google Sign-in.
    op.alter_column(
        "oauth_states",
        "user_id",
        existing_type=sa.INTEGER(),
        nullable=True,
    )

    # Enforce OAuth purpose rules.
    op.create_check_constraint(
        "ck_oauth_state_purpose_user",
        "oauth_states",
        "(purpose = 'login' AND user_id IS NULL) OR "
        "(purpose = 'connect' AND user_id IS NOT NULL)",
    )

    op.alter_column(
        "users",
        "email",
        existing_type=sa.VARCHAR(length=100),
        type_=sa.String(length=255),
        existing_nullable=False,
    )

    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.VARCHAR(length=255),
        nullable=True,
    )


def downgrade() -> None:
    """Downgrade schema."""

    connection = op.get_bind()

    has_passwordless_users = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM users WHERE password_hash IS NULL)")
    ).scalar()

    if has_passwordless_users:
        raise RuntimeError("Cannot downgrade: passwordless users exist.")

    has_long_emails = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM users WHERE LENGTH(email) > 100)")
    ).scalar()

    if has_long_emails:
        raise RuntimeError("Cannot downgrade: emails exceed 100 characters.")

    has_login_states = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM oauth_states WHERE user_id IS NULL)")
    ).scalar()

    if has_login_states:
        raise RuntimeError("Cannot downgrade: Google login states exist.")

    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.VARCHAR(length=255),
        nullable=False,
    )

    op.alter_column(
        "users",
        "email",
        existing_type=sa.String(length=255),
        type_=sa.VARCHAR(length=100),
        existing_nullable=False,
    )

    op.drop_constraint(
        "ck_oauth_state_purpose_user",
        "oauth_states",
        type_="check",
    )

    op.alter_column(
        "oauth_states",
        "user_id",
        existing_type=sa.INTEGER(),
        nullable=False,
    )

    op.drop_column("oauth_states", "purpose")

    oauth_purpose.drop(op.get_bind(), checkfirst=True)

    op.drop_index(
        op.f("ix_google_identities_user_id"),
        table_name="google_identities",
    )

    op.drop_table("google_identities")
