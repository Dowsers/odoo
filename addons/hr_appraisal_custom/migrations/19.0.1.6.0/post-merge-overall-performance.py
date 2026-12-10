# -*- coding: utf-8 -*-
"""Merge the fields of the "Overall Performance" tab that said the same thing twice.

Up to version 19.0.1.5.0, the tab had two overall ratings on the same five-level scale ("Global
Performance" and "Overall Rating") and two free texts ("Global Performance Comment" and "Global
Performance Notes"). This version keeps the overall rating and the comment. At the end of the
upgrade, Odoo deletes the description of the two fields that the code no longer declares, and drops
their columns (``ir.model.data._process_end``). Before that, this script carries their content
over:

- an interview without an overall rating gets the level of its former "Global Performance";
- when both ratings are set and differ, the overall rating keeps its value, and a note in the
  chatter of the interview records the other one, in the language of the manager (or else of the
  employee, or else of the company);
- the notes are added to the comment, after a blank line, unless the comment already says the same.

It then recomputes what depends on these values: the average of the criteria, whose computation
this version changes (a criterion without a rating is no longer counted), and the last appraisal
rating of the employees.
"""
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.sql import column_exists

_logger = logging.getLogger('odoo.addons.hr_appraisal_custom.migrations')

# level of the former "Global Performance": the overall rating of the same level
LEVELS = {
    'unsatisfactory': '1',
    'below_expectations': '2',
    'meets_expectations': '3',
    'above_expectations': '4',
    'exceptional': '5',
}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    if column_exists(cr, 'hr_appraisal_custom', 'global_performance'):
        merge_ratings(env)
    if column_exists(cr, 'hr_appraisal_custom', 'global_performance_notes'):
        merge_notes(cr)
    env.invalidate_all()

    appraisals = env['hr.appraisal.custom'].with_context(active_test=False).search([])
    env.add_to_compute(appraisals._fields['overall_score'], appraisals)
    employees = appraisals.employee_id
    for name in ('last_appraisal_date', 'last_appraisal_rating'):
        env.add_to_compute(employees._fields[name], employees)
    env.flush_all()


def merge_ratings(env):
    cr = env.cr
    cr.execute("""
        SELECT id, global_performance, overall_rating
          FROM hr_appraisal_custom
         WHERE global_performance IS NOT NULL
         ORDER BY id
    """)
    filled, kept = [], []
    for appraisal_id, former, rating in cr.fetchall():
        level = LEVELS.get(former)
        if level and not rating:
            cr.execute("UPDATE hr_appraisal_custom SET overall_rating = %s WHERE id = %s", [level, appraisal_id])
            filled.append(appraisal_id)
        elif level != rating:
            kept.append((appraisal_id, former))
    env.invalidate_all()
    for appraisal_id, former in kept:
        record_former_rating(env['hr.appraisal.custom'].browse(appraisal_id), former)
    _logger.info(
        "Overall rating taken from the former \"Global Performance\": interviews %s; "
        "other value recorded in the chatter: interviews %s",
        filled, [appraisal_id for appraisal_id, _former in kept],
    )


def record_former_rating(appraisal, former):
    people = (appraisal.manager_id.user_id.partner_id, appraisal.employee_id.user_id.partner_id,
              (appraisal.employee_id.company_id or appraisal.company_id).partner_id)
    lang = next((partner.lang for partner in people if partner.lang), 'en_US')
    appraisal = appraisal.with_context(lang=lang)
    env = appraisal.env
    # labels of the former field, as the form displayed them
    labels = {
        'unsatisfactory': env._("Unsatisfactory"),
        'below_expectations': env._("Below Expectations"),
        'meets_expectations': env._("Meets Expectations"),
        'above_expectations': env._("Above Expectations"),
        'exceptional': env._("Exceptional"),
    }
    rating = appraisal._fields['overall_rating']
    kept = dict(rating._description_selection(env)).get(appraisal.overall_rating, '')
    appraisal._message_log(body=env._(
        "Before its two overall ratings were merged, this interview also had the overall performance "
        "\"%(former)s\". It keeps the overall rating \"%(kept)s\".",
        former=labels.get(former, former), kept=kept,
    ))


def merge_notes(cr):
    cr.execute("""
        UPDATE hr_appraisal_custom
           SET global_performance_comment = CASE
                   WHEN COALESCE(btrim(global_performance_comment), '') = '' THEN global_performance_notes
                   ELSE global_performance_comment || E'\\n\\n' || global_performance_notes
               END
         WHERE COALESCE(btrim(global_performance_notes), '') <> ''
           AND btrim(global_performance_notes) IS DISTINCT FROM btrim(global_performance_comment)
     RETURNING id
    """)
    _logger.info("Notes added to the comment on the overall performance: interviews %s",
                 sorted(appraisal_id for appraisal_id, in cr.fetchall()))
