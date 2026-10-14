"""strengthen data integrity, append-only triggers, and activity indexes

Revision ID: 003_data_integrity
Revises: 002_user_subject_id
Create Date: 2026-10-14 21:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '003_data_integrity'
down_revision: Union[str, None] = '002_user_subject_id'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Unique constraint: Prevent duplicate role names per space
    unique_constraints = [uc['name'] for uc in insp.get_unique_constraints('roles')]
    if 'uq_space_role_name' not in unique_constraints:
        with op.batch_alter_table('roles') as batch_op:
            batch_op.create_unique_constraint('uq_space_role_name', ['space_id', 'name'])

    # 2. Composite index: Optimize space-scoped event history & activity queries
    indexes = [ix['name'] for ix in insp.get_indexes('events')]
    if 'ix_events_space_id_timestamp' not in indexes:
        op.create_index(
            op.f('ix_events_space_id_timestamp'),
            'events',
            ['space_id', 'timestamp'],
            unique=False
        )

    # 3. Check constraint: Guarantee non-negative item quantity
    check_constraints = [ck['name'] for ck in insp.get_check_constraints('items')]
    if 'ck_items_quantity_non_negative' not in check_constraints:
        with op.batch_alter_table('items') as batch_op:
            batch_op.create_check_constraint('ck_items_quantity_non_negative', 'quantity >= 0')

    # 4. PostgreSQL TRUNCATE trigger: Enforce event append-only against TRUNCATE commands
    if bind.dialect.name == 'postgresql':
        op.execute("""
            DROP TRIGGER IF EXISTS prevent_event_truncate ON events;
            CREATE TRIGGER prevent_event_truncate
            BEFORE TRUNCATE ON events
            FOR EACH STATEMENT EXECUTE FUNCTION prevent_event_modification();
        """)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if bind.dialect.name == 'postgresql':
        op.execute("DROP TRIGGER IF EXISTS prevent_event_truncate ON events;")

    check_constraints = [ck['name'] for ck in insp.get_check_constraints('items')]
    if 'ck_items_quantity_non_negative' in check_constraints:
        with op.batch_alter_table('items') as batch_op:
            batch_op.drop_constraint('ck_items_quantity_non_negative', type_='check')

    indexes = [ix['name'] for ix in insp.get_indexes('events')]
    if 'ix_events_space_id_timestamp' in indexes:
        op.drop_index(op.f('ix_events_space_id_timestamp'), table_name='events')

    unique_constraints = [uc['name'] for uc in insp.get_unique_constraints('roles')]
    if 'uq_space_role_name' in unique_constraints:
        with op.batch_alter_table('roles') as batch_op:
            batch_op.drop_constraint('uq_space_role_name', type_='unique')
