/**
 * Geometry of the requirement map. Pure functions: the same projects, teams
 * and requirements always give the same map.
 */

export const PROJECT_MIN_RADIUS = 36;
export const PROJECT_MAX_RADIUS = 72;
export const PROJECT_GAP = 14;
export const TEAM_PADDING = 18;
export const TEAM_EMPTY_RADIUS = 58;
export const TEAM_MIN_RADIUS = 64;
export const TEAM_MAX_RADIUS = 130;
export const TEAM_GAP = 60;
export const MAP_MARGIN = 40;
// Screens are wider than high: the teams spread to the sides, as much as it
// takes for the map to fill a screen of this width for a height of 1.
const TARGET_ASPECT = 2;
const TEAM_STRETCHES = [1, 1.4, 1.8, 2.3, 2.9, 3.6];
const SPIRAL_ANGLE = 0.2;
const SPIRAL_PITCH = 3;

function round(value) {
    return Math.round(value * 10) / 10;
}

/** Radius of a bubble whose area follows `value`, between `min` and `max`. */
export function bubbleRadius(value, maxValue, min, max) {
    if (!value || maxValue <= 0) {
        return min;
    }
    return min + (max - min) * Math.sqrt(Math.min(value / maxValue, 1));
}

/**
 * Places circles one after the other, each at the first free place met on a
 * spiral that unrolls from the centre. Sets `x` and `y` on every circle and
 * returns the circle that encloses them all.
 *
 * @param {{r: number}[]} circles the first ones end up in the middle
 * @param {number} gap least distance between two circles
 * @param {number} [stretch=1] horizontal stretch of the spiral
 */
export function packCircles(circles, gap, stretch = 1) {
    const placed = [];
    for (const circle of circles) {
        circle.x = 0;
        circle.y = 0;
        for (let step = 1; placed.length; step++) {
            const angle = step * SPIRAL_ANGLE;
            const x = Math.cos(angle) * angle * SPIRAL_PITCH * stretch;
            const y = Math.sin(angle) * angle * SPIRAL_PITCH;
            if (placed.every((other) => Math.hypot(other.x - x, other.y - y) >= other.r + circle.r + gap)) {
                circle.x = x;
                circle.y = y;
                break;
            }
        }
        placed.push(circle);
    }
    return enclose(placed);
}

/** A circle around the given circles, close to the smallest one. */
export function enclose(circles) {
    if (!circles.length) {
        return { x: 0, y: 0, r: 0 };
    }
    let x = 0;
    let y = 0;
    for (const circle of circles) {
        x += circle.x / circles.length;
        y += circle.y / circles.length;
    }
    let r = 0;
    // Move the centre towards the farthest circle, less and less.
    for (let iteration = 0; iteration < 60; iteration++) {
        let farthest = null;
        r = 0;
        for (const circle of circles) {
            const reach = Math.hypot(circle.x - x, circle.y - y) + circle.r;
            if (reach > r) {
                r = reach;
                farthest = circle;
            }
        }
        const pull = 0.5 / (iteration + 2);
        x += (farthest.x - x) * pull;
        y += (farthest.y - y) * pull;
    }
    r = 0;
    for (const circle of circles) {
        r = Math.max(r, Math.hypot(circle.x - x, circle.y - y) + circle.r);
    }
    return { x, y, r };
}

/**
 * Places the teams and their projects.
 *
 * @param {Object[]} teams `{ key, projects: [{ id, value }], value, isLast }`:
 *      the biggest teams go in the middle, those with `isLast` on the outside
 * @param {Object} options
 * @param {boolean} options.showProjects false: one bubble per team only
 * @returns {{ width: number, height: number }} size of the map; `x`, `y` and
 *      `r` are set on every team and project
 */
export function placeTeams(teams, { showProjects }) {
    const projects = teams.flatMap((team) => team.projects);
    if (showProjects) {
        const maxValue = Math.max(1, ...projects.map((project) => project.value));
        for (const team of teams) {
            for (const project of team.projects) {
                project.r = bubbleRadius(project.value, maxValue, PROJECT_MIN_RADIUS, PROJECT_MAX_RADIUS);
            }
            // Biggest projects in the middle of their team.
            const sorted = [...team.projects].sort((a, b) => b.r - a.r || a.id - b.id);
            const circle = packCircles(sorted, PROJECT_GAP);
            for (const project of team.projects) {
                project.x -= circle.x;
                project.y -= circle.y;
            }
            team.r = team.projects.length ? circle.r + TEAM_PADDING : TEAM_EMPTY_RADIUS;
        }
    } else {
        const maxValue = Math.max(1, ...teams.map((team) => team.value));
        for (const team of teams) {
            team.r = bubbleRadius(team.value, maxValue, TEAM_MIN_RADIUS, TEAM_MAX_RADIUS);
        }
    }
    const order = new Map(teams.map((team, index) => [team, index]));
    const sorted = [...teams].sort(
        (a, b) => Boolean(a.isLast) - Boolean(b.isLast) || b.r - a.r || order.get(a) - order.get(b)
    );
    // The spiral is stretched in several ways: the one that fills the screen best is kept.
    let best = null;
    for (const stretch of TEAM_STRETCHES) {
        const circles = sorted.map((team) => ({ r: team.r }));
        packCircles(circles, TEAM_GAP, stretch);
        const box = boundingBox(circles);
        const zoom = Math.min(TARGET_ASPECT / (box.right - box.left || 1), 1 / (box.bottom - box.top || 1));
        if (!best || zoom > best.zoom * 1.001) {
            best = { zoom, circles, box };
        }
    }
    sorted.forEach((team, index) => {
        team.x = best.circles[index].x;
        team.y = best.circles[index].y;
    });
    const { left, top, right, bottom } = best.box;
    // Every coordinate becomes positive, with a margin around the map.
    for (const team of teams) {
        team.x = round(team.x - left + MAP_MARGIN);
        team.y = round(team.y - top + MAP_MARGIN);
        team.r = round(team.r);
        for (const project of team.projects) {
            project.x = round(project.x + team.x);
            project.y = round(project.y + team.y);
            project.r = round(project.r || 0);
        }
    }
    return {
        width: Math.ceil(right - left + 2 * MAP_MARGIN),
        height: Math.ceil(bottom - top + 2 * MAP_MARGIN),
    };
}

function boundingBox(circles) {
    const box = { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity };
    for (const circle of circles) {
        box.left = Math.min(box.left, circle.x - circle.r);
        box.top = Math.min(box.top, circle.y - circle.r);
        box.right = Math.max(box.right, circle.x + circle.r);
        box.bottom = Math.max(box.bottom, circle.y + circle.r);
    }
    return circles.length ? box : { left: 0, top: 0, right: 0, bottom: 0 };
}

function towards(from, to, distance) {
    const length = Math.hypot(to.x - from.x, to.y - from.y) || 1;
    return {
        x: from.x + ((to.x - from.x) / length) * distance,
        y: from.y + ((to.y - from.y) / length) * distance,
    };
}

/**
 * An arrow from the edge of a bubble to the edge of another one. It bends to
 * the left of its way, so that the arrow that comes back does not cover it.
 *
 * @param {{x: number, y: number, r: number}} from
 * @param {{x: number, y: number, r: number}} to
 * @param {number} width width of the line
 * @returns {{ path: string, head: string, curve: Object }} the line, its head,
 *      and the three points of the curve (see `curvePoint`)
 */
export function makeArrow(from, to, width = 2) {
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const distance = Math.hypot(dx, dy) || 1;
    const bend = Math.min(distance * 0.16, 70);
    const control = {
        x: (from.x + to.x) / 2 + (dy / distance) * bend,
        y: (from.y + to.y) / 2 - (dx / distance) * bend,
    };
    const headLength = 9 + width * 1.5;
    const headWidth = 7 + width * 1.5;
    const start = towards(from, control, from.r + 2);
    const tip = towards(to, control, to.r + 3);
    const base = towards(tip, control, headLength);
    const ux = (tip.x - base.x) / headLength;
    const uy = (tip.y - base.y) / headLength;
    const left = { x: base.x - (uy * headWidth) / 2, y: base.y + (ux * headWidth) / 2 };
    const right = { x: base.x + (uy * headWidth) / 2, y: base.y - (ux * headWidth) / 2 };
    return {
        path: `M${round(start.x)},${round(start.y)} Q${round(control.x)},${round(control.y)} ${round(base.x)},${round(base.y)}`,
        head: `M${round(tip.x)},${round(tip.y)} L${round(left.x)},${round(left.y)} L${round(right.x)},${round(right.y)} Z`,
        curve: { start, control, end: base },
    };
}

/** Point of a curve, from its start (0) to its end (1). */
export function curvePoint({ start, control, end }, t) {
    const a = (1 - t) * (1 - t);
    const b = 2 * (1 - t) * t;
    const c = t * t;
    return { x: a * start.x + b * control.x + c * end.x, y: a * start.y + b * control.y + c * end.y };
}

// Labels keep their size on screen when the map is zoomed out: sizes are taken a little large.
const LABEL_HALF_HEIGHT = 13;
const LABEL_CLEARANCE = 10;
const LABEL_POSITIONS = [0.5, 0.4, 0.6, 0.3, 0.7, 0.22, 0.78];
const LABEL_OFFSETS = [0, 20, -20, 36, -36, 54, -54];
// Labels are flat: stacking two of them takes less room than putting them side by side.
const LABEL_SHIFTS = [0, 2 * LABEL_HALF_HEIGHT, -2 * LABEL_HALF_HEIGHT];

/**
 * Chooses where the label of each arrow goes: on its arrow or right next to
 * it, where it hides the bubbles and the other labels the least. Sets `x` and
 * `y` on every arrow.
 *
 * @param {{ curve: Object, label: string }[]} arrows
 * @param {{x: number, y: number, r: number}[]} bubbles
 */
export function placeLabels(arrows, bubbles) {
    const placed = [];
    for (const arrow of arrows) {
        const halfWidth = Math.min(6 + arrow.label.length * 3.8, 128);
        // A label is about as wide as three circles side by side.
        const spots = [-halfWidth + LABEL_HALF_HEIGHT, 0, halfWidth - LABEL_HALF_HEIGHT];
        const { start, end } = arrow.curve;
        const length = Math.hypot(end.x - start.x, end.y - start.y) || 1;
        const normal = { x: -(end.y - start.y) / length, y: (end.x - start.x) / length };
        let best = null;
        for (const position of LABEL_POSITIONS) {
            const onCurve = curvePoint(arrow.curve, position);
            for (const offset of LABEL_OFFSETS) {
                for (const shift of LABEL_SHIFTS) {
                    const x = onCurve.x + normal.x * offset;
                    const y = onCurve.y + normal.y * offset + shift;
                    let room = Infinity;
                    for (const spot of spots) {
                        for (const bubble of bubbles) {
                            room = Math.min(room, Math.hypot(bubble.x - (x + spot), bubble.y - y) - bubble.r - LABEL_HALF_HEIGHT);
                        }
                    }
                    for (const other of placed) {
                        const overlapX = halfWidth + other.halfWidth - Math.abs(other.x - x);
                        const overlapY = 2 * LABEL_HALF_HEIGHT - Math.abs(other.y - y);
                        if (overlapX > 0 && overlapY > 0) {
                            // Two labels on top of each other cannot be read: worse than the edge of a bubble.
                            room = Math.min(room, -3 * Math.min(overlapX, overlapY));
                        }
                    }
                    // Enough room is enough: then the nearest to the middle of the arrow wins.
                    const distance = Math.abs(offset) + Math.abs(shift);
                    const score = Math.min(room, LABEL_CLEARANCE) - distance * 0.12 - Math.abs(position - 0.5) * 12;
                    if (!best || score > best.score) {
                        best = { score, x, y };
                    }
                }
            }
        }
        arrow.x = round(best.x);
        arrow.y = round(best.y);
        placed.push({ x: best.x, y: best.y, halfWidth });
    }
}

/** A straight arrow from the edge of a bubble to a point (arrow being drawn). */
export function makeLinkLine(from, point) {
    const distance = Math.hypot(point.x - from.x, point.y - from.y);
    if (distance <= from.r + 4) {
        return null;
    }
    const start = towards(from, point, from.r);
    const base = towards(point, from, 11);
    const ux = (point.x - base.x) / 11;
    const uy = (point.y - base.y) / 11;
    return {
        path: `M${round(start.x)},${round(start.y)} L${round(base.x)},${round(base.y)}`,
        head: `M${round(point.x)},${round(point.y)} L${round(base.x - uy * 5)},${round(base.y + ux * 5)} L${round(base.x + uy * 5)},${round(base.y - ux * 5)} Z`,
    };
}

/** The topmost circle that contains the point, if any. */
export function circleAt(circles, point, except) {
    for (let index = circles.length - 1; index >= 0; index--) {
        const circle = circles[index];
        if (circle !== except && Math.hypot(circle.x - point.x, circle.y - point.y) <= circle.r) {
            return circle;
        }
    }
    return null;
}
