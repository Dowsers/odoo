# -*- coding: utf-8 -*-
import importlib.util
from datetime import date

from lxml import etree

from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import SQL
from odoo.tools.misc import file_path

MIGRATION = 'hr_appraisal_custom/migrations/19.0.1.6.0/post-merge-overall-performance.py'


def run_migration(env):
    """Run the script of version 19.0.1.6.0 as an upgrade from 19.0.1.5.0 does."""
    spec = importlib.util.spec_from_file_location('post_merge_overall_performance', file_path(MIGRATION))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    env.flush_all()
    module.migrate(env.cr, '19.0.1.5.0')
    env.invalidate_all()


@tagged('post_install', '-at_install')
class TestOverallPerformance(TransactionCase):
    """The "Overall Performance" tab has one overall rating, one comment, and the average of the
    criteria that have a rating."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Appraisal = cls.env['hr.appraisal.custom']
        cls.employee = cls.env['hr.employee'].create({'name': 'Rated employee'})

    def interview(self, ratings=(), **values):
        """An annual interview with one criterion per (manager rating, weight); a rating of False
        leaves its criterion without rating."""
        return self.Appraisal.create({
            'employee_id': self.employee.id,
            'appraisal_type': 'annual',
            'criteria_ids': [
                (0, 0, {'name': 'Criterion %s' % index, 'manager_rating': rating, 'weight': weight})
                for index, (rating, weight) in enumerate(ratings)
            ],
            **values,
        })

    def former_columns(self):
        """The two columns that version 19.0.1.5.0 had and that this version no longer declares."""
        self.env.cr.execute("""
            ALTER TABLE hr_appraisal_custom
                ADD COLUMN global_performance varchar,
                ADD COLUMN global_performance_notes text
        """)

    def set_columns(self, appraisal, **values):
        self.env.flush_all()
        for column, value in values.items():
            self.env.cr.execute(SQL(
                "UPDATE hr_appraisal_custom SET %s = %s WHERE id = %s",
                SQL.identifier(column), value, appraisal.id,
            ))
        self.env.invalidate_all()

    # The tab

    def test_one_overall_rating_and_one_comment(self):
        for name in ('global_performance', 'global_performance_notes'):
            self.assertNotIn(name, self.Appraisal._fields)
        arch = etree.fromstring(self.Appraisal.get_view(view_type='form')['arch'])
        page = arch.xpath("//page[@name='overall_performance']")[0]
        self.assertEqual(
            [node.get('name') for node in page.xpath("./group[1]//field")],
            ['overall_rating', 'overall_score', 'global_performance_comment'],
        )

    def test_average_of_the_rated_criteria(self):
        for ratings, average in (
            ((('3', 1.0), ('4', 1.0), (False, 1.0)), 3.5),   # a criterion without rating is not counted
            ((('5', 2.0), ('2', 1.0)), 4.0),                 # each rating weighs its weight
            (((False, 1.0),), 0.0),                          # nothing rated yet
            ((), 0.0),
        ):
            with self.subTest(ratings=ratings):
                self.assertAlmostEqual(self.interview(ratings).overall_score, average)

    def test_average_takes_the_employee_rating_until_the_manager_rates(self):
        appraisal = self.interview(criteria_ids=[
            (0, 0, {'name': 'Rated by the employee only', 'self_rating': '2'}),
            (0, 0, {'name': 'Rated by both', 'self_rating': '5', 'manager_rating': '3'}),
        ])
        self.assertAlmostEqual(appraisal.overall_score, 2.5)

    def test_labels_in_french(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.env.ref('base.module_hr_appraisal_custom')._update_translations('fr_FR', overwrite=True)
        fields = self.Appraisal.with_context(lang='fr_FR').fields_get(
            ['overall_rating', 'overall_score', 'global_performance_comment'])
        self.assertEqual(fields['overall_rating']['string'], 'Note globale')
        self.assertEqual(fields['overall_score']['string'], 'Moyenne des critères')
        self.assertIn("Un critère sans note n'est pas compté.", fields['overall_score']['help'])
        self.assertEqual(fields['global_performance_comment']['string'], 'Commentaire sur la performance globale')

    # The upgrade from 19.0.1.5.0

    def test_upgrade_carries_the_former_rating_over(self):
        self.former_columns()
        empty = self.interview()
        same = self.interview(overall_rating='3')
        other = self.interview(overall_rating='4')
        alone = self.interview(overall_rating='2')
        self.set_columns(empty, global_performance='below_expectations')
        self.set_columns(same, global_performance='meets_expectations')
        self.set_columns(other, global_performance='exceptional')
        messages = {appraisal: appraisal.message_ids for appraisal in (empty, same, other, alone)}

        run_migration(self.env)

        self.assertEqual(empty.overall_rating, '2')
        self.assertEqual(same.overall_rating, '3')
        self.assertEqual(other.overall_rating, '4', "the overall rating keeps its value")
        self.assertEqual(alone.overall_rating, '2')
        note = other.message_ids - messages[other]
        self.assertEqual(len(note), 1, "the other value is recorded in the chatter")
        self.assertIn('Exceptional', note.body)
        self.assertIn('Exceeds Expectations', note.body)
        for appraisal in (empty, same, alone):
            self.assertEqual(appraisal.message_ids, messages[appraisal])

    def test_note_of_the_upgrade_in_the_language_of_the_manager(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.env.ref('base.module_hr_appraisal_custom')._update_translations('fr_FR', overwrite=True)
        self.employee.company_id.partner_id.lang = 'en_US'
        manager_user = new_test_user(self.env, login='french_manager', groups='base.group_user', lang='fr_FR')
        manager = self.env['hr.employee'].create({'name': 'French manager', 'user_id': manager_user.id})
        self.former_columns()
        appraisal = self.interview(overall_rating='4', manager_id=manager.id)
        self.set_columns(appraisal, global_performance='below_expectations')
        messages = appraisal.message_ids

        run_migration(self.env)

        body = str((appraisal.message_ids - messages).body)
        self.assertIn('Avant la fusion de ses deux notes globales', body)
        self.assertIn('Inférieure aux attentes', body)
        self.assertIn('Supérieure aux attentes', body)

    def test_upgrade_adds_the_notes_to_the_comment(self):
        self.former_columns()
        cases = {
            'notes only': (False, 'Promotion discussed', 'Promotion discussed'),
            'both': ('A very good year', 'Promotion discussed', 'A very good year\n\nPromotion discussed'),
            'same text': ('A very good year', 'A very good year', 'A very good year'),
            'comment only': ('A very good year', None, 'A very good year'),
        }
        appraisals = {}
        for case, (comment, notes, _result) in cases.items():
            appraisals[case] = self.interview(global_performance_comment=comment)
            self.set_columns(appraisals[case], global_performance_notes=notes)

        run_migration(self.env)

        for case, (_comment, _notes, result) in cases.items():
            with self.subTest(case=case):
                self.assertEqual(appraisals[case].global_performance_comment, result)

    def test_upgrade_recomputes_what_depends_on_the_ratings(self):
        self.former_columns()
        appraisal = self.interview([('4', 1.0), (False, 1.0)], state='done', date_close=date(2026, 12, 1))
        # as version 19.0.1.5.0 left them: the criterion without rating counted as a 0
        self.set_columns(appraisal, overall_score=2.0, global_performance='above_expectations')
        self.assertFalse(self.employee.last_appraisal_rating)

        run_migration(self.env)

        self.assertAlmostEqual(appraisal.overall_score, 4.0)
        self.assertEqual(self.employee.last_appraisal_rating, '4')

    def test_upgrade_of_a_database_without_the_former_columns(self):
        appraisal = self.interview([('3', 1.0)], overall_rating='3', global_performance_comment='Fine')
        run_migration(self.env)
        self.assertEqual(appraisal.overall_rating, '3')
        self.assertEqual(appraisal.global_performance_comment, 'Fine')
        self.assertAlmostEqual(appraisal.overall_score, 3.0)
