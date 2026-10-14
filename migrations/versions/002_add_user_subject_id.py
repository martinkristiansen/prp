"""add user subject_id for stable identity mapping

Revision ID: 002_user_subject_id
Revises: 001_initial
Create Date: 2026-10-14 20:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '002_user_subject_id'
down_revision: Union[str, None] = '001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [c['name'] for c in insp.get_columns('users')]
    ucs = [uc['name'] for uc in insp.get_unique_constraints('users')]
    idxs = [ix['name'] for ix in insp.get_indexes('users')]

    with op.batch_alter_table('users') as batch_op:
        if 'subject_id' not in cols:
            batch_op.add_column(sa.Column('subject_id', sa.String(length=255), nullable=True))
        if op.f('ix_users_subject_id') not in idxs and 'ix_users_subject_id' not in idxs:
            batch_op.create_index(op.f('ix_users_subject_id'), ['subject_id'], unique=False)
        if 'uq_space_user_subject' not in ucs:
            batch_op.create_unique_constraint('uq_space_user_subject', ['space_id', 'subject_id'])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    ucs = [uc['name'] for uc in insp.get_unique_constraints('users')]
    idxs = [ix['name'] for ix in insp.get_indexes('users')]
    cols = [c['name'] for c in insp.get_columns('users')]

    with op.batch_alter_table('users') as batch_op:
        if 'uq_space_user_subject' in ucs:
            batch_op.drop_constraint('uq_space_user_subject', type_='unique')
        if op.f('ix_users_subject_id') in idxs or 'ix_users_subject_id' in idxs:
            batch_op.drop_index(op.f('ix_users_subject_id'))
        if 'subject_id' in cols:
            batch_op.drop_column('subject_id')
