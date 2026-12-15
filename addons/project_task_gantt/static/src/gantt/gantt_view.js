import { registry } from "@web/core/registry";
import { TaskGanttArchParser } from "./gantt_arch_parser";
import { TaskGanttController } from "./gantt_controller";
import { TaskGanttModel } from "./gantt_model";
import { TaskGanttRenderer } from "./gantt_renderer";

export const taskGanttView = {
    type: "task_gantt",
    Controller: TaskGanttController,
    Renderer: TaskGanttRenderer,
    Model: TaskGanttModel,
    ArchParser: TaskGanttArchParser,
    searchMenuTypes: ["filter", "groupBy", "favorite"],

    props: (genericProps, view) => ({
        ...genericProps,
        Model: view.Model,
        Renderer: view.Renderer,
        archInfo: new view.ArchParser().parse(genericProps.arch),
    }),
};

registry.category("views").add("task_gantt", taskGanttView);
