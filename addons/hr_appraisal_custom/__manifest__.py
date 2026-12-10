# -*- coding: utf-8 -*-
{
    'name': 'Employee Appraisal Management',
    'version': '19.0.1.6.0',
    'category': 'Human Resources',
    'summary': 'Manage employee appraisals and performance reviews',
    'description': """
Employee Appraisal Management
=============================
This module allows you to:
* Create and manage employee appraisals
* Define appraisal templates with customizable criteria
* Schedule periodic appraisals for employees
* Track appraisal history
* Generate appraisal reports

Two kinds of interviews share the same form:

* the annual appraisal: objectives to review, criteria, technical and key
  competencies, working conditions, objectives of the coming year, overall
  performance;
* the professional interview: career development, training needs, values
  and corporate social responsibility.

From one year to the next, an annual appraisal starts with the objectives
that the previous appraisal of the employee set for the coming year, and
with its competencies, to be evaluated again ("Carry Over" button, also
applied when the appraisal is created). A first appraisal takes its criteria
and competencies from its template.

A professional interview can start from the answers of the previous one: the
same button fills the answers that are still empty and lists the training
needs again. It only does so on request, for a user who can read the previous
interview.

Once an interview is completed, the people who can read it download it as a
PDF document ("Download PDF" button): a cover page, then every section of the
form with the acknowledgments and the signatures. The layout is drawn with
ReportLab (report/appraisal_pdf.py); the logo is the one of the company.

Each acknowledgment box is signed by the person it belongs to, from their own
account: the employee signs the employee box, the manager or the evaluator the
other one. The interview records who signed and when. A signature covers the
content: once a box is signed, the content and that box can no longer be
changed until the people who signed remove their signature. A completed
interview is closed; its manager or its evaluator can return it to the
signature step (models/hr_appraisal_signature.py).

An interview is read by the employee, the manager and the evaluator named on
it, and by the manager of the employee ("My Appraisals" menu). The members of
the HR manager group (Employees: Administrator) and of the Appraisal Manager
group read and change every interview ("All Appraisals" menu). Record rules:
security/hr_appraisal_custom_security.xml.

The "Overall Performance" tab of the annual appraisal has one overall rating
and one comment, next to the average of the criteria: the ratings of the
criteria weighted by their weight, a criterion without a rating not being
counted.

French translation: i18n/fr.po.

Features:
---------
* Appraisal forms with rating scales
* Self-assessment and manager assessment
* Goal setting and tracking
* Feedback and comments
* Email notifications
* Appraisal calendar view
    """,
    'author': 'Custom Development',
    'website': '',
    'license': 'LGPL-3',
    'depends': ['hr', 'mail', 'calendar'],
    'data': [
        'security/hr_appraisal_custom_security.xml',
        'security/ir.model.access.csv',
        'views/hr_appraisal_views.xml',
        'views/hr_appraisal_custom_views.xml',
        'views/hr_appraisal_template_views.xml',
        'views/hr_employee_views.xml',
        'views/menus.xml',
        'wizard/hr_appraisal_request_wizard_views.xml',
        'data/ir_cron.xml',
        'data/mail_template_data.xml',
        'data/hr_appraisal_template_data.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
