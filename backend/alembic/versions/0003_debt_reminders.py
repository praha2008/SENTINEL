"""debt reminders on people

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('people', sa.Column('remind_every_days', sa.Integer(), server_default='3', nullable=False))
    op.add_column('people', sa.Column('last_reminded_at', sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint('ck_person_remind', 'people', 'remind_every_days BETWEEN 0 AND 30')


def downgrade() -> None:
    op.drop_constraint('ck_person_remind', 'people', type_='check')
    op.drop_column('people', 'last_reminded_at')
    op.drop_column('people', 'remind_every_days')
