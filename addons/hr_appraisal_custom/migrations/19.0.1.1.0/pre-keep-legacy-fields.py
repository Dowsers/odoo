# -*- coding: utf-8 -*-
"""Keep the description of the fields and selection values the code no longer declares.

The database still describes three fields and 29 selection values that an earlier version of this
module declared. Their XML ids belong to the module and are not flagged ``noupdate``: at the end of
an upgrade, Odoo deletes such records when the module no longer provides them
(``ir.model.data._process_end``), and it drops the columns of the fields it deletes.

Removing them is a decision of its own, to be taken on purpose: some records still hold these
selection values. Until then, this script flags these XML ids ``noupdate``, and the upgrade deletes
nothing. To let Odoo remove them later, set ``noupdate`` back to false on these XML ids.
"""

LEGACY_FIELDS = (
    'field_hr_appraisal_request_wizard__deadline',
    'field_hr_appraisal_request_wizard__send_notification',
    'field_hr_employee__last_appraisal_id',
)

LEGACY_SELECTION_VALUES = (
    'selection__hr_appraisal_competency__competency_type__key',
    'selection__hr_appraisal_competency__mastery_level__acquired',
    'selection__hr_appraisal_competency__mastery_level__in_progress',
    'selection__hr_appraisal_competency__mastery_level__not_applicable',
    'selection__hr_appraisal_competency__mastery_level__not_relevant',
    'selection__hr_appraisal_criteria_line__category__behavior',
    'selection__hr_appraisal_criteria_line__category__goals',
    'selection__hr_appraisal_criteria_line__category__other',
    'selection__hr_appraisal_criteria_line__category__performance',
    'selection__hr_appraisal_criteria_line__category__skills',
    'selection__hr_appraisal_custom__employee_acknowledgment__with_reservation',
    'selection__hr_appraisal_custom__employee_acknowledgment__without_reservation',
    'selection__hr_appraisal_custom__evaluator_acknowledgment__with_reservation',
    'selection__hr_appraisal_custom__evaluator_acknowledgment__without_reservation',
    'selection__hr_appraisal_goal__state__cancelled',
    'selection__hr_appraisal_goal__state__done',
    'selection__hr_appraisal_goal__state__draft',
    'selection__hr_appraisal_objective__achievement__exceeded',
    'selection__hr_appraisal_objective__achievement__met',
    'selection__hr_appraisal_objective__achievement__na',
    'selection__hr_appraisal_objective__achievement__not_met',
    'selection__hr_appraisal_objective__achievement__partially_met',
    'selection__hr_appraisal_template_criteria__category__behavior',
    'selection__hr_appraisal_template_criteria__category__goals',
    'selection__hr_appraisal_template_criteria__category__other',
    'selection__hr_appraisal_template_criteria__category__performance',
    'selection__hr_appraisal_template_criteria__category__skills',
    'selection__hr_employee__appraisal_frequency__annual',
    'selection__hr_employee__appraisal_frequency__biannual',
)


def migrate(cr, version):
    cr.execute(
        """
        UPDATE ir_model_data
           SET noupdate = TRUE
         WHERE module = 'hr_appraisal_custom'
           AND noupdate IS NOT TRUE
           AND (
                (model = 'ir.model.fields' AND name IN %s)
             OR (model = 'ir.model.fields.selection' AND name IN %s)
           )
        """,
        [LEGACY_FIELDS, LEGACY_SELECTION_VALUES],
    )
