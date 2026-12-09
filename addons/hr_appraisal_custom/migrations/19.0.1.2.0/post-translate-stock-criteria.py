# -*- coding: utf-8 -*-
"""Give their French name to the criteria of the default template.

The default template, its criteria and the copies of these criteria on the appraisals were created
in English, and their names are plain data: the translation file of the module does not reach
them. Where French is installed, this script renames the ones that still carry the English name.
A criterion that was renamed or added by hand is left as it is, and so is a description that was
edited. The three categories of the default template get their French label the same way.
"""

# (English name, French name, English description, French description)
STOCK_TEMPLATE = (
    'Standard Performance Review',
    'Évaluation standard de la performance',
    'A comprehensive performance review template covering key areas of employee evaluation.',
    "Modèle complet d'évaluation de la performance, qui couvre les principaux domaines d'appréciation d'un salarié.",
)
STOCK_CRITERIA = (
    ('Job Knowledge', 'Connaissance du poste',
     'Understanding of job duties, responsibilities, and required skills',
     'Compréhension des missions, des responsabilités et des compétences requises pour le poste'),
    ('Quality of Work', 'Qualité du travail',
     'Accuracy, thoroughness, and reliability of work output',
     'Exactitude, rigueur et fiabilité du travail rendu'),
    ('Productivity', 'Productivité',
     'Volume of work accomplished and efficiency',
     'Volume de travail accompli et efficacité'),
    ('Communication Skills', 'Communication',
     'Ability to express ideas clearly, listen effectively, and share information',
     "Capacité à exprimer clairement ses idées, à écouter et à partager l'information"),
    ('Problem Solving', 'Résolution de problèmes',
     'Ability to identify issues, analyze situations, and find effective solutions',
     'Capacité à repérer les problèmes, à analyser les situations et à trouver des solutions efficaces'),
    ('Teamwork', 'Travail en équipe',
     'Collaboration with colleagues and contribution to team goals',
     "Collaboration avec les collègues et contribution aux objectifs de l'équipe"),
    ('Initiative', "Esprit d'initiative",
     'Self-motivation and proactive approach to work',
     'Motivation et approche proactive du travail'),
    ('Attendance & Punctuality', 'Assiduité et ponctualité',
     'Reliability in attendance and meeting schedules',
     'Assiduité et respect des horaires'),
)
# (value stored by the default template, French label): the category is free text
STOCK_CATEGORIES = (
    ('performance', 'Performance'),
    ('skills', 'Compétences'),
    ('behavior', 'Comportement'),
)
TABLES = (
    ('hr_appraisal_template', (STOCK_TEMPLATE,)),
    ('hr_appraisal_template_criteria', STOCK_CRITERIA),
    ('hr_appraisal_criteria_line', STOCK_CRITERIA),
)


def migrate(cr, version):
    cr.execute("SELECT 1 FROM res_lang WHERE code = 'fr_FR' AND active")
    if not cr.fetchone():
        return
    for table, rows in TABLES:
        for name, french_name, description, french_description in rows:
            # the description first: it is found by the English name
            cr.execute(
                f"UPDATE {table} SET description = %s WHERE name = %s AND description = %s",  # noqa: S608
                [french_description, name, description],
            )
            cr.execute(f"UPDATE {table} SET name = %s WHERE name = %s", [french_name, name])  # noqa: S608
    for table in ('hr_appraisal_template_criteria', 'hr_appraisal_criteria_line'):
        for category, french_category in STOCK_CATEGORIES:
            cr.execute(f"UPDATE {table} SET category = %s WHERE category = %s", [french_category, category])  # noqa: S608
