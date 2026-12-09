# -*- coding: utf-8 -*-
"""Let the selection values that the code declares again follow the code.

The 19.0.1.1.0 script flagged ``noupdate`` the XML ids of the selection values that only the
database still described, so that an upgrade would not delete them. This version declares most of
them again: the type of a key competency, the mastery levels, the achievement of an objective and
the acknowledgments with or without reservation. Their XML ids must no longer be flagged, or their
labels would not follow the code.
"""

REDECLARED_SELECTION_VALUES = (
    'selection__hr_appraisal_competency__competency_type__key',
    'selection__hr_appraisal_competency__mastery_level__acquired',
    'selection__hr_appraisal_competency__mastery_level__in_progress',
    'selection__hr_appraisal_competency__mastery_level__not_applicable',
    'selection__hr_appraisal_custom__employee_acknowledgment__with_reservation',
    'selection__hr_appraisal_custom__employee_acknowledgment__without_reservation',
    'selection__hr_appraisal_custom__evaluator_acknowledgment__with_reservation',
    'selection__hr_appraisal_custom__evaluator_acknowledgment__without_reservation',
    'selection__hr_appraisal_objective__achievement__exceeded',
    'selection__hr_appraisal_objective__achievement__met',
    'selection__hr_appraisal_objective__achievement__na',
    'selection__hr_appraisal_objective__achievement__not_met',
    'selection__hr_appraisal_objective__achievement__partially_met',
)


def migrate(cr, version):
    cr.execute(
        """
        UPDATE ir_model_data
           SET noupdate = FALSE
         WHERE module = 'hr_appraisal_custom'
           AND model = 'ir.model.fields.selection'
           AND noupdate IS TRUE
           AND name IN %s
        """,
        [REDECLARED_SELECTION_VALUES],
    )
