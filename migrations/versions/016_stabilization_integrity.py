"""stabilization integrity: membership access_expires_at, OD-18 original_profile uniqueness, container self-parent check

Revision ID: 016_stabilization_integrity
Revises: 015_drop_legacy_users
Create Date: 2026-12-06 15:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "016_stabilization_integrity"
down_revision: Union[str, None] = "015_drop_legacy_users"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    # 1. Add authoritative access_expires_at on space_memberships (DEC-001 / BUG-001)
    op.add_column(
        "space_memberships",
        sa.Column("access_expires_at", sa.DateTime(timezone=True), nullable=True),
    )

    # Backfill access_expires_at from currently linked GUEST profiles
    if dialect == "postgresql":
        op.execute(
            sa.text(
                """
                UPDATE space_memberships sm
                SET access_expires_at = mp.expires_at
                FROM member_profiles mp
                WHERE mp.space_id = sm.space_id
                  AND mp.membership_id = sm.id
                  AND mp.profile_kind = 'GUEST'
                  AND mp.expires_at IS NOT NULL
                  AND sm.access_expires_at IS NULL
                """
            )
        )
    else:
        op.execute(
            sa.text(
                """
                UPDATE space_memberships
                SET access_expires_at = (
                    SELECT mp.expires_at
                    FROM member_profiles mp
                    WHERE mp.space_id = space_memberships.space_id
                      AND mp.membership_id = space_memberships.id
                      AND mp.profile_kind = 'GUEST'
                      AND mp.expires_at IS NOT NULL
                    LIMIT 1
                )
                WHERE access_expires_at IS NULL
                """
            )
        )

    # 2. Enforce reverse OD-18 uniqueness: one SpaceMembership per original_profile_id within a Space (DEC-004 / BUG-004)
    op.create_index(
        "uq_space_memberships_space_original_profile",
        "space_memberships",
        ["space_id", "original_profile_id"],
        unique=True,
        postgresql_where=sa.text("original_profile_id IS NOT NULL"),
        sqlite_where=sa.text("original_profile_id IS NOT NULL"),
    )

    # 3. DB-level guard against container self-parenting (DISC-013)
    if dialect == "sqlite":
        with op.batch_alter_table("containers") as batch_op:
            batch_op.create_check_constraint(
                "ck_containers_no_self_parent",
                "parent_id IS NULL OR parent_id <> id",
            )
    else:
        op.create_check_constraint(
            "ck_containers_no_self_parent",
            "containers",
            "parent_id IS NULL OR parent_id <> id",
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "sqlite":
        with op.batch_alter_table("containers") as batch_op:
            batch_op.drop_constraint("ck_containers_no_self_parent", type_="check")
    else:
        op.drop_constraint("ck_containers_no_self_parent", "containers", type_="check")

    op.drop_index("uq_space_memberships_space_original_profile", table_name="space_memberships")
    op.drop_column("space_memberships", "access_expires_at")
