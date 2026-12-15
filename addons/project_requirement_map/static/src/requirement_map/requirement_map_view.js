import { registry } from "@web/core/registry";
import { RequirementMapArchParser } from "./requirement_map_arch_parser";
import { RequirementMapController } from "./requirement_map_controller";
import { RequirementMapModel } from "./requirement_map_model";
import { RequirementMapRenderer } from "./requirement_map_renderer";

export const requirementMapView = {
    type: "requirement_map",
    Controller: RequirementMapController,
    Renderer: RequirementMapRenderer,
    Model: RequirementMapModel,
    ArchParser: RequirementMapArchParser,
    searchMenuTypes: ["filter", "favorite"],

    props: (genericProps, view) => ({
        ...genericProps,
        Model: view.Model,
        Renderer: view.Renderer,
        archInfo: new view.ArchParser().parse(genericProps.arch),
    }),
};

registry.category("views").add("requirement_map", requirementMapView);
