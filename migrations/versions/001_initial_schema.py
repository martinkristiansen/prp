"""initial schema and event immutability

Revision ID: 001_initial
Revises: 
Create Date: 2026-10-14 17:50:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = insp.get_table_names()

    # 1. Standard tabellopprettelse (Autogenerert av Alembic basert på modellene)
    if 'spaces' not in existing_tables:
        op.create_table('spaces',
            sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint('id')
        )
    
    if 'roles' not in existing_tables:
        op.create_table('roles',
            sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('space_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('name', sa.String(length=50), nullable=False),
            sa.ForeignKeyConstraint(['space_id'], ['spaces.id'], ),
            sa.PrimaryKeyConstraint('id')
        )
    
    if 'users' not in existing_tables:
        op.create_table('users',
            sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('space_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('role_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('email', sa.String(length=255), nullable=False),
            sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ),
            sa.ForeignKeyConstraint(['space_id'], ['spaces.id'], ),
            sa.PrimaryKeyConstraint('id')
        )
    
    if 'events' not in existing_tables:
        op.create_table('events',
            sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('space_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('actor_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('timestamp', sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column('event_type', sa.String(length=50), nullable=False),
            sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
            sa.ForeignKeyConstraint(['space_id'], ['spaces.id'], ),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_events_space_id'), 'events', ['space_id'], unique=False)
        op.create_index(op.f('ix_events_timestamp'), 'events', ['timestamp'], unique=False)
    
    if 'containers' not in existing_tables:
        op.create_table('containers',
            sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('space_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('parent_id', postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('code', sa.String(length=50), nullable=True),
            sa.Column('container_type', sa.String(length=30), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(['parent_id'], ['containers.id'], ),
            sa.ForeignKeyConstraint(['space_id'], ['spaces.id'], ),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('space_id', 'code', name='uq_space_container_code')
        )
        op.create_index(op.f('ix_containers_parent_id'), 'containers', ['parent_id'], unique=False)
        op.create_index(op.f('ix_containers_space_id'), 'containers', ['space_id'], unique=False)
    
    if 'items' not in existing_tables:
        op.create_table('items',
            sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('space_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('container_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('name', sa.String(length=150), nullable=False),
            sa.Column('quantity', sa.Numeric(precision=10, scale=2), nullable=False),
            sa.Column('unit', sa.String(length=20), nullable=False),
            sa.Column('status', sa.String(length=30), nullable=False),
            sa.Column('tags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(['container_id'], ['containers.id'], ),
            sa.ForeignKeyConstraint(['space_id'], ['spaces.id'], ),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_items_container_id'), 'items', ['container_id'], unique=False)
        op.create_index(op.f('ix_items_space_id'), 'items', ['space_id'], unique=False)

    # 2. IMMUTABILITY TRIGGER (Kjernen i Epic A)
    # Hindrer all oppdatering og sletting av records i event-tabellen
    if bind.dialect.name == 'postgresql':
        op.execute("""
            CREATE OR REPLACE FUNCTION prevent_event_modification()
            RETURNS TRIGGER AS $$
            BEGIN
                RAISE EXCEPTION 'PRP Invariant Violation: Events are append-only. UPDATE and DELETE are strictly forbidden.';
            END;
            $$ LANGUAGE plpgsql;
        """)
        
        op.execute("""
            DROP TRIGGER IF EXISTS prevent_event_update_delete ON events;
            CREATE TRIGGER prevent_event_update_delete
            BEFORE UPDATE OR DELETE ON events
            FOR EACH ROW EXECUTE FUNCTION prevent_event_modification();
        """)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        op.execute("DROP TRIGGER IF EXISTS prevent_event_update_delete ON events;")
        op.execute("DROP FUNCTION IF EXISTS prevent_event_modification();")
    
    op.drop_table('items')
    op.drop_table('containers')
    op.drop_table('events')
    op.drop_table('users')
    op.drop_table('roles')
    op.drop_table('spaces')