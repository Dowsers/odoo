export class RequirementMapArchParser {
    parse(arch) {
        return {
            limit: parseInt(arch.getAttribute("limit")) || 500,
        };
    }
}
