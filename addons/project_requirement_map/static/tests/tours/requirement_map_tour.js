import { queryOne } from "@odoo/hoot-dom";
import { registry } from "@web/core/registry";

const project = (name) => `.o_rm_project:has(.o_rm_project_name:contains(${name}))`;
const team = (name) => `.o_rm_team:has(.o_rm_team_name:contains(${name}))`;
const label = (name) => `.o_rm_arrow_label:contains(${name})`;

/**
 * Drags the anchor of the step to the middle of a bubble. The default drop
 * point of the tours is the top of the target: for a circle, its very edge.
 */
async function dropInBubble(helpers, selector) {
    const rect = queryOne(selector).getBoundingClientRect();
    await helpers.drag_and_drop(selector, {
        position: { top: rect.height / 2, left: rect.width / 2 },
        relative: true,
    });
}

registry.category("web_tour.tours").add("project_requirement_map_tour", {
    steps: () => [
        {
            content: "The map of every project is displayed",
            trigger: ".o_requirement_map_view .o_rm_renderer",
        },
        {
            content: "Keep the projects of the tour",
            trigger: ".o_searchview_input",
            run: "edit Map Tour",
        },
        {
            trigger: ".o_searchview_autocomplete .o-dropdown-item:contains(Map Tour)",
            run: "click",
        },
        {
            content: "Three projects: two in their team, one without team, and one requirement",
            trigger: `.o_rm_renderer:not(:has(.o_rm_project:nth-child(n+4 of .o_rm_project)))`,
        },
        {
            trigger: `${team("Map Tour Team 1")} .o_rm_team_count:contains(1)`,
        },
        {
            trigger: `${team("Map Tour Team 2")} .o_rm_team_count:contains(1)`,
        },
        {
            trigger: `${project("Map Tour C")}[data-team-key=none]`,
        },
        {
            trigger: label("Map Tour Review"),
        },
        {
            content: "Drop the project C in the team 2",
            trigger: project("Map Tour C"),
            run: (helpers) => dropInBubble(helpers, team("Map Tour Team 2")),
        },
        {
            trigger: `.o_notification:contains(Map Tour C):contains(Map Tour Team 2)`,
        },
        {
            trigger: `${team("Map Tour Team 2")} .o_rm_team_count:contains(2)`,
        },
        {
            trigger: `${project("Map Tour C")}:not([data-team-key=none])`,
        },
        {
            content: "Draw an arrow from the project A to the project C: A needs something from C",
            trigger: `${project("Map Tour A")} .o_rm_link_handle:not(:visible)`,
            run: (helpers) => dropInBubble(helpers, project("Map Tour C")),
        },
        {
            content: "The requirement opens, with its two projects: name it and save it",
            trigger: ".modal .o_form_view .o_field_widget[name=name] input",
            run: "edit Map Tour Library",
        },
        {
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "The arrow of the new requirement is on the map",
            trigger: label("Map Tour Library"),
        },
        {
            content: "Open the other requirement from its arrow, and mark it as satisfied",
            trigger: label("Map Tour Review"),
            run: "click",
        },
        {
            trigger: ".modal .o_form_view .o_statusbar_status button[data-value=done]",
            run: "click",
        },
        {
            trigger: ".modal .o_form_view .o_statusbar_status button[data-value=done].o_arrow_button_current",
        },
        {
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "A satisfied requirement leaves the map",
            trigger: `.o_rm_renderer:not(:has(${label("Map Tour Review")}))`,
        },
        {
            content: "... until the satisfied requirements are asked for",
            trigger: "#o_rm_done_input",
            run: "click",
        },
        {
            trigger: `${label("Map Tour Review")}.o_rm_state_done`,
        },
        {
            content: "Select the project A: the panel lists what it needs",
            trigger: project("Map Tour A"),
            run: "click",
        },
        {
            trigger: ".o_rm_panel[data-panel-type=project] .o_rm_panel_item:contains(Map Tour Library)",
        },
        {
            trigger: ".o_rm_panel[data-panel-type=project] .o_rm_panel_item:contains(Map Tour Review)",
        },
        {
            content: "The teams only: the requirements are added up from team to team",
            trigger: ".o_rm_button_level[data-level=teams]",
            run: "click",
        },
        {
            trigger: `.o_rm_level_teams:not(:has(.o_rm_project)) ${team("Map Tour Team 1")}`,
        },
        {
            trigger: label("Map Tour Library"),
        },
        {
            content: "An administrator places the teams, for every user",
            trigger: ".o_rm_button_arrange",
            run: "click",
        },
        {
            content: "Nothing to save as long as no team has moved",
            trigger: ".o_rm_arranging .o_rm_button_arrange_save:disabled",
        },
        {
            content: "Drag the team 1 to the top left corner of the map",
            trigger: team("Map Tour Team 1"),
            async run(helpers) {
                await helpers.drag_and_drop(".o_rm_viewport", {
                    position: { top: 40, left: 40 },
                    relative: true,
                });
            },
        },
        {
            content: "Save: this is now the map of every user",
            trigger: ".o_rm_button_arrange_save:enabled",
            run: "click",
        },
        {
            trigger: ".o_notification:contains(every user)",
        },
        {
            trigger: ".o_rm_renderer:not(.o_rm_arranging) .o_rm_button_arrange",
        },
    ],
});
