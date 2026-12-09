# -*- coding: utf-8 -*-
import io

import polib

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import trans_export


@tagged('post_install', '-at_install')
class TestFrenchTranslation(TransactionCase):
    """The appraisals are used in French: every label of the module has a French translation."""

    def test_every_term_of_the_module_is_translated(self):
        translations = {
            entry.msgid: entry.msgstr
            for entry in polib.pofile(file_path('hr_appraisal_custom/i18n/fr.po'))
            if not entry.obsolete
        }
        buffer = io.BytesIO()
        trans_export(False, ['hr_appraisal_custom'], buffer, 'po', self.env)
        terms = [entry.msgid for entry in polib.pofile(buffer.getvalue().decode())]

        self.assertGreater(len(terms), 100, "the export must list the terms of the module")
        missing = sorted(term for term in terms if not translations.get(term))
        self.assertFalse(missing, "terms without a French translation in i18n/fr.po:\n%s" % '\n'.join(missing))

    def test_appraisal_in_french(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.env.ref('base.module_hr_appraisal_custom')._update_translations('fr_FR', overwrite=True)
        Appraisal = self.env['hr.appraisal.custom'].with_context(lang='fr_FR')

        fields = Appraisal.fields_get(['employee_id', 'appraisal_type', 'state', 'global_performance'])
        self.assertEqual(fields['employee_id']['string'], 'Salarié')
        self.assertEqual(dict(fields['appraisal_type']['selection']), {
            'annual': "Entretien d'appréciation",
            'professional': 'Entretien professionnel',
        })
        self.assertEqual(dict(fields['state']['selection'])['draft'], 'Brouillon')
        self.assertEqual(dict(fields['global_performance']['selection'])['meets_expectations'], 'Conforme aux attentes')

        arch = Appraisal.get_view(view_type='form')['arch']
        for label in ('Compétences clés', 'Conditions de travail', 'Évolution professionnelle', 'Accusé de réception'):
            with self.subTest(label=label):
                self.assertIn(label, arch)

        menu = self.env.ref('hr_appraisal_custom.menu_hr_appraisal_my').with_context(lang='fr_FR')
        self.assertEqual(menu.name, 'Mes entretiens')
