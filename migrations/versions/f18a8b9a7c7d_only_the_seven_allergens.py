"""only the seven allergens

Revision ID: f18a8b9a7c7d
Revises: 5a9a348d183f
Create Date: 2026-12-24 12:31:06.190211

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f18a8b9a7c7d"
down_revision: str | Sequence[str] | None = "5a9a348d183f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# For website accounts: takes out every allergy outside the seven. When nothing else is left,
# the question counts as not answered (NULL). "No allergies" (an empty list) stays as it is.
ONLY_THE_SEVEN = """
    UPDATE profiles SET
        allergens = NULLIF(
            ARRAY(
                SELECT name FROM unnest(profiles.allergens) AS name
                WHERE name IN ('peanut', 'tree_nut', 'dairy', 'gluten', 'egg', 'soy', 'shellfish')
            ),
            '{}'
        ),
        other_allergies = '{}',
        version = profiles.version + 1
    FROM users
    WHERE users.id = profiles.user_id AND users.email IS NOT NULL AND (
        profiles.other_allergies <> '{}' OR NOT profiles.allergens <@
        CAST(ARRAY['peanut', 'tree_nut', 'dairy', 'gluten', 'egg', 'soy', 'shellfish'] AS varchar[])
    )
"""


def upgrade() -> None:
    """Upgrade data. No table changes."""
    op.execute(ONLY_THE_SEVEN)


def downgrade() -> None:
    """Nothing to undo: the words that were taken out are not kept."""
