# -*- coding: utf-8 -*-
"""Keep the description of the mastery levels that this version replaces.

Until version 19.0.1.1.0 the code declared four mastery levels, '1' to '4' (Developing, Competent,
Proficient, Expert). This version replaces them with the levels of the appraisal form: not
applicable, being acquired, acquired, expert. At the end of the upgrade, Odoo would delete the
description of the four former levels, which the module no longer provides
(``ir.model.data._process_end``).

Like the 19.0.1.1.0 script for the other values that only the database still describes, this
script flags their XML ids ``noupdate``: the upgrade deletes nothing, and removing them remains a
decision of its own. To let Odoo remove them later, set ``noupdate`` back to false on these XML ids.

The competencies evaluated on the former scale get the closest level of the new one.

Version 19.0.1.2.1 removes the four former levels: kept in the database, they were still offered in
the list of mastery levels (``migrations/19.0.1.2.1/pre-remove-obsolete-choices.py``).
"""

REPLACED_SELECTION_VALUES = (
    'selection__hr_appraisal_competency__mastery_level__1',
    'selection__hr_appraisal_competency__mastery_level__2',
    'selection__hr_appraisal_competency__mastery_level__3',
    'selection__hr_appraisal_competency__mastery_level__4',
)

# Developing, Competent, Proficient, Expert
CLOSEST_LEVEL = {
    '1': 'in_progress',
    '2': 'acquired',
    '3': 'acquired',
    '4': 'expert',
}


def migrate(cr, version):
    cr.execute(
        """
        UPDATE ir_model_data
           SET noupdate = TRUE
         WHERE module = 'hr_appraisal_custom'
           AND model = 'ir.model.fields.selection'
           AND noupdate IS NOT TRUE
           AND name IN %s
        """,
        [REPLACED_SELECTION_VALUES],
    )
    for former, level in CLOSEST_LEVEL.items():
        cr.execute(
            "UPDATE hr_appraisal_competency SET mastery_level = %s WHERE mastery_level = %s",
            [level, former],
        )
