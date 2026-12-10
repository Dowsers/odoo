# -*- coding: utf-8 -*-
"""Forget the translations of the field label that this version rewords.

This version renames "Overall Score" to "Criteria Average": the value is the average of the
ratings of the criteria, not a rating of its own. An upgrade updates the English label of a field,
but keeps the translations that the database already has: it only loads from the translation file
of the module the ones that are missing. Without this script, the French label would remain
"Score global".

The script removes the translations of the reworded label; the upgrade then loads the new ones
(same rule as ``migrations/19.0.1.3.0/pre-forget-reworded-help.py``).
"""

# (model, field) of the labels that this version rewords
REWORDED_LABELS = (
    ('hr.appraisal.custom', 'overall_score'),
)


def migrate(cr, version):
    for model, field_name in REWORDED_LABELS:
        cr.execute(
            """
            UPDATE ir_model_fields
               SET field_description = jsonb_build_object('en_US', field_description -> 'en_US')
             WHERE model = %s
               AND name = %s
               AND field_description ? 'en_US'
            """,
            [model, field_name],
        )
