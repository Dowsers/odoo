export class TaskGanttArchParser {
    parse(arch) {
        const groupBy = arch.getAttribute("default_group_by") || "";
        return {
            dateStart: arch.getAttribute("date_start") || "planned_date_begin",
            dateStop: arch.getAttribute("date_stop") || "date_deadline",
            defaultGroupBy: groupBy
                .split(",")
                .map((name) => name.trim())
                .filter(Boolean),
            limit: parseInt(arch.getAttribute("limit")) || 2000,
        };
    }
}
