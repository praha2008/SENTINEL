"""payee aliases (remembered payee names)

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('payee_aliases',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('match_type', sa.String(length=8), nullable=False),
    sa.Column('pattern', sa.String(length=160), nullable=False),
    sa.Column('display_name', sa.String(length=120), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("match_type IN ('upi','name')", name='ck_payee_alias_type'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'match_type', 'pattern', name='uq_payee_alias')
    )
    op.create_index(op.f('ix_payee_aliases_user_id'), 'payee_aliases', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_payee_aliases_user_id'), table_name='payee_aliases')
    op.drop_table('payee_aliases')
