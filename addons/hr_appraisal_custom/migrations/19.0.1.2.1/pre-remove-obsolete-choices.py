# -*- coding: utf-8 -*-
"""Remove from the database the choices that the code no longer declares.

For a user with a language, Odoo builds a selection list from the choices described in the database
(``ir.model.fields.selection``), not from the code. The scripts of versions 19.0.1.1.0 and
19.0.1.2.0 kept the description of the choices that the code had stopped declaring, by flagging
their XML ids ``noupdate``. These choices were therefore still offered in the lists: nine mastery
levels instead of four, seven states of a goal instead of four, six appraisal frequencies instead
of four. Odoo refuses to save a record with one of them.

This script removes them. The records that hold a former choice first get the choice that replaced
it. A former choice is kept, and reported in the log, when a record still holds it afterwards, when
a server action sets it, or when another module describes it.

The three former fields that the 19.0.1.1.0 script keeps are not concerned: no screen offers them.
"""
import logging

from odoo.tools import SQL
from odoo.tools.sql import column_exists

_logger = logging.getLogger('odoo.addons.hr_appraisal_custom.migrations')

OBSOLETE_CHOICES = (
    'selection__hr_appraisal_competency__mastery_level__1',
    'selection__hr_appraisal_competency__mastery_level__2',
    'selection__hr_appraisal_competency__mastery_level__3',
    'selection__hr_appraisal_competency__mastery_level__4',
    'selection__hr_appraisal_competency__mastery_level__not_relevant',
    # the category of a criterion is now a free text
    'selection__hr_appraisal_criteria_line__category__behavior',
    'selection__hr_appraisal_criteria_line__category__goals',
    'selection__hr_appraisal_criteria_line__category__other',
    'selection__hr_appraisal_criteria_line__category__performance',
    'selection__hr_appraisal_criteria_line__category__skills',
    'selection__hr_appraisal_goal__state__cancelled',
    'selection__hr_appraisal_goal__state__done',
    'selection__hr_appraisal_goal__state__draft',
    'selection__hr_appraisal_template_criteria__category__behavior',
    'selection__hr_appraisal_template_criteria__category__goals',
    'selection__hr_appraisal_template_criteria__category__other',
    'selection__hr_appraisal_template_criteria__category__performance',
    'selection__hr_appraisal_template_criteria__category__skills',
    'selection__hr_employee__appraisal_frequency__annual',
    'selection__hr_employee__appraisal_frequency__biannual',
)

# (table, column): {former choice: the choice that replaced it}. The mastery levels '1' to '4' were
# replaced by the 19.0.1.2.0 script. A cancelled goal has no equivalent among the current states.
REPLACED_BY = {
    ('hr_employee', 'appraisal_frequency'): {
        'annual': 'annually',            # Yearly
        'biannual': 'semi_annually',     # Every 6 Months
    },
    ('hr_appraisal_competency', 'mastery_level'): {
        'not_relevant': 'not_applicable',
    },
    ('hr_appraisal_goal', 'state'): {
        'draft': 'not_started',
        'done': 'achieved',
    },
}


def _reason_to_keep(cr, choice_id, model, field_name, field_type, stored, value):
    cr.execute(
        """
        SELECT 1
          FROM ir_model_data
         WHERE model = 'ir.model.fields.selection' AND res_id = %s AND module != 'hr_appraisal_custom'
         LIMIT 1
        """,
        [choice_id],
    )
    if cr.rowcount:
        return "another module describes it"
    cr.execute("SELECT 1 FROM ir_act_server WHERE selection_value = %s LIMIT 1", [choice_id])
    if cr.rowcount:
        return "a server action sets it"
    table = model.replace('.', '_')
    if field_type == 'selection' and stored and column_exists(cr, table, field_name):
        cr.execute(SQL(
            "SELECT 1 FROM %s WHERE %s = %s LIMIT 1",
            SQL.identifier(table), SQL.identifier(field_name), value,
        ))
        if cr.rowcount:
            return "records still hold it"
    return None


def migrate(cr, version):
    for (table, column), replacements in REPLACED_BY.items():
        for former, current in replacements.items():
            cr.execute(SQL(
                "UPDATE %s SET %s = %s WHERE %s = %s",
                SQL.identifier(table), SQL.identifier(column), current, SQL.identifier(column), former,
            ))

    cr.execute(
        """
        SELECT choice.id, data.name, field.model, field.name, field.ttype, field.store, choice.value
          FROM ir_model_data data
          JOIN ir_model_fields_selection choice ON choice.id = data.res_id
          JOIN ir_model_fields field ON field.id = choice.field_id
         WHERE data.module = 'hr_appraisal_custom'
           AND data.model = 'ir.model.fields.selection'
           AND data.name IN %s
         ORDER BY data.name
        """,
        [OBSOLETE_CHOICES],
    )
    removed = []
    for choice_id, xmlid, *described in cr.fetchall():
        reason = _reason_to_keep(cr, choice_id, *described)
        if reason:
            _logger.warning("The former choice %s is kept: %s.", xmlid, reason)
        else:
            removed.append(choice_id)
    if removed:
        cr.execute(
            "DELETE FROM ir_model_data WHERE model = 'ir.model.fields.selection' AND res_id IN %s",
            [tuple(removed)],
        )
        cr.execute("DELETE FROM ir_model_fields_selection WHERE id IN %s", [tuple(removed)])
