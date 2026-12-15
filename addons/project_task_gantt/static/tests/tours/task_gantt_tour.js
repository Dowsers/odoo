import { registry } from "@web/core/registry";

const bar = (name) => `.o_tg_bar:has(.o_tg_bar_label:contains(${name}), .o_tg_bar_label_after:contains(${name}))`;

registry.category("web_tour.tours").add("project_task_gantt_tour", {
    steps: () => [
        {
            content: "The chart of every project is displayed",
            trigger: ".o_task_gantt_view .o_tg_renderer",
        },
        {
            content: "Keep the tasks of the tour",
            trigger: ".o_searchview_input",
            run: "edit Gantt Tour",
        },
        {
            trigger: ".o_searchview_autocomplete .o-dropdown-item:contains(Gantt Tour)",
            run: "click",
        },
        {
            content: "The project, its milestone, the three tasks and two bars",
            trigger: ".o_tg_left_row.o_tg_group_row:contains(Gantt Tour Project)",
        },
        {
            trigger: ".o_tg_milestone:contains(Gantt Tour Milestone)",
        },
        {
            trigger: ".o_tg_left_row:contains(Gantt Tour C)",
        },
        {
            trigger: `.o_tg_grid:not(:has(${bar("Gantt Tour C")}))`,
        },
        {
            content: "Zoom on the days, then back on the weeks",
            trigger: ".o_tg_button_scale[data-scale=day]",
            run: "click",
        },
        {
            trigger: ".o_tg_button_scale[data-scale=day].active",
        },
        {
            trigger: ".o_tg_button_scale[data-scale=week]",
            run: "click",
        },
        {
            trigger: ".o_tg_button_scale[data-scale=week].active",
        },
        {
            content: "Fold and unfold the groups",
            trigger: ".o_tg_button_collapse",
            run: "click",
        },
        {
            trigger: ".o_tg_renderer:not(:has(.o_tg_task_name))",
        },
        {
            trigger: ".o_tg_button_expand",
            run: "click",
        },
        {
            content: "Move the task A seven days later: where the task B is",
            trigger: bar("Gantt Tour A"),
            async run(helpers) {
                // Weeks: 18 pixels a day. The bar is taken by its middle and
                // dropped 7 days further. The drop point is given on the
                // chart, which does not move, and not on the bar, which does.
                const barRect = helpers.anchor.getBoundingClientRect();
                const gridRect = document.querySelector(".o_tg_grid").getBoundingClientRect();
                await helpers.drag_and_drop(".o_tg_grid", {
                    position: {
                        top: barRect.top - gridRect.top + barRect.height / 2,
                        left: barRect.left - gridRect.left + barRect.width / 2 + 7 * 18,
                    },
                    relative: true,
                });
            },
        },
        {
            trigger: ".o_notification:contains(Dates updated)",
        },
        {
            content: "B must wait for A: drag the handle of A to B",
            // The handle only shows when the pointer is over the bar.
            trigger: `${bar("Gantt Tour A")} .o_tg_link_handle:not(:visible)`,
            async run(helpers) {
                await helpers.drag_and_drop(bar("Gantt Tour B"), {
                    position: { top: 11, left: 20 },
                    relative: true,
                });
            },
        },
        {
            trigger: ".o_tg_arrow",
        },
        {
            content: "Plan the task C with a click on its row",
            trigger: ".o_tg_row.o_tg_unplanned",
            run: "click",
        },
        {
            trigger: bar("Gantt Tour C"),
        },
        {
            content: "Open the task A from its name",
            trigger: ".o_tg_task_name:contains(Gantt Tour A)",
            run: "click",
        },
        {
            trigger: ".modal .o_form_view .o_field_widget[name=planned_date_begin]",
        },
        {
            trigger: ".modal .btn-close",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
        },
    ],
});
