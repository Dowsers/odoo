# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Project - Requirement Map',
    'version': '19.0.1.1.0',
    'category': 'Services/Project',
    'summary': 'Map what the projects and the teams need from each other',
    'description': """
Project - Requirement Map
=========================
A map of the requirements between the projects and the teams, for the Project
application:

* a requirement says what a project needs from another project, with a
  description, a status (to do, in progress, satisfied) and the tasks that
  answer it;
* each project belongs to a team (a department, new field of the project);
* the map draws one bubble per team, the bubbles of its projects inside,
  sized by their number of tasks, and one arrow from the project that needs
  something to the project that must provide it;
* an arrow is drawn with the mouse, from one project to another, and a project
  is moved to another team by dragging its bubble;
* a click on a project or on a team highlights its arrows and lists what it
  needs and what is expected from it;
* a second level shows the teams only, with the requirements added up from
  team to team;
* the map places the teams by itself, until an administrator of Project
  arranges them by hand: that layout is then the one of every user.

Nothing has a date on this map: it shows who needs what from whom, and how the
work is spread between the teams.
    """,
    'author': 'Custom Development',
    'website': '',
    'license': 'LGPL-3',
    'depends': ['project', 'hr'],
    'data': [
        'security/project_requirement_security.xml',
        'security/ir.model.access.csv',
        'views/project_requirement_views.xml',
        'views/project_project_views.xml',
        'views/project_task_views.xml',
        'views/project_requirement_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'project_requirement_map/static/src/requirement_map/**/*',
        ],
        'web.assets_tests': [
            'project_requirement_map/static/tests/tours/**/*',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': False,
}
