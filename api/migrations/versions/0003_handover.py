"""handover details, signature, repair costs, recovery codes

Columns only: a backup from an older version restores cleanly and is then upgraded.
"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

COLUMNS = {
    'organisations': [('currency', sa.String())],
    'users': [('recovery_hash', sa.String())],
    'inspections': [('customer_name', sa.String()), ('booking_ref', sa.String()), ('odometer', sa.Integer()),
                    ('fuel', sa.Integer()), ('notes', sa.String()), ('signature', sa.JSON()),
                    ('signed_name', sa.String()), ('signed_at', sa.DateTime(timezone=True))],
    'findings': [('severity', sa.String()), ('repair_cost', sa.Integer())],
}


def upgrade():
    for table, columns in COLUMNS.items():
        for name, type_ in columns:
            op.add_column(table, sa.Column(name, type_, nullable=True))


def downgrade():
    for table, columns in COLUMNS.items():
        for name, _ in columns:
            op.drop_column(table, name)
