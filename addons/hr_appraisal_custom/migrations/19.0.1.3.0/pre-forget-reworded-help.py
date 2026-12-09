# -*- coding: utf-8 -*-
"""Forget the translations of the help texts that this version rewords.

This version rewords the help of the "Previous Interview" field: a professional interview can now
take over the answers of the previous one. An upgrade updates the English text of the help of a
field, but keeps the translations that the database already has: it only loads from the translation
file of the module the ones that are missing. Without this script, the French help would go on
describing the former behaviour.

The script removes the translations of the reworded help texts; the upgrade then loads the new
ones. The label of a field (``field_description``) follows the same rule.
"""

# (model, field) of the help texts that this version rewords
REWORDED_HELP = (
    ('hr.appraisal.custom', 'previous_appraisal_id'),
)


def migrate(cr, version):
    for model, field_name in REWORDED_HELP:
        cr.execute(
            """
            UPDATE ir_model_fields
               SET help = jsonb_build_object('en_US', help -> 'en_US')
             WHERE model = %s
               AND name = %s
               AND help ? 'en_US'
            """,
            [model, field_name],
        )
