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
// Least room between two teams that an administrator has placed by hand.
export const TEAM_ARRANGED_GAP = 16;
export const MAP_MARGIN = 40;
// Screens are wider than high: the teams spread to the sides, as much as it
// takes for the map to fill a screen of this width for a height of 1.
const TARGET_ASPECT = 2;
const TEAM_STRETCHES = [1, 1.4, 1.8, 2.3, 2.9, 3.6];
const SPIRAL_ANGLE = 0.2;
const SPIRAL_PITCH = 3;
// Teams placed by hand that overlap are moved apart all together, up to this many times their distances.
const MAX_SPREAD = 3;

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
 * @param {Object} [options.positions] `{ team key: [x, y] }`: where an
 *      administrator has put the teams. The teams that are not in it are
 *      placed next to the others; without any, the map places every team.
 * @param {boolean} [options.exact] the positions are taken as they are, even
 *      if teams overlap (while they are being arranged)
 * @returns {{ left: number, top: number, width: number, height: number }}
 *      the rectangle the map takes; `x`, `y` and `r` are set on every team
 *      and project
 */
export function placeTeams(teams, { showProjects, positions = null, exact = false }) {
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
    const arranged = sorted.filter((team) => isPosition(positions && positions[team.key]));
    if (arranged.length) {
        for (const team of arranged) {
            [team.x, team.y] = positions[team.key];
        }
        if (!exact) {
            spreadCircles(arranged, TEAM_ARRANGED_GAP);
        }
        placeBeside(
            arranged,
            sorted.filter((team) => !arranged.includes(team))
        );
        return finishTeams(teams, boundingBox(teams));
    }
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
    // Every coordinate becomes positive, with a margin around the map.
    for (const team of teams) {
        team.x += MAP_MARGIN - best.box.left;
        team.y += MAP_MARGIN - best.box.top;
    }
    return finishTeams(teams, boundingBox(teams));
}

function isPosition(position) {
    return Array.isArray(position) && position.length === 2 && position.every(Number.isFinite);
}

/** Rounds the teams, puts their projects around their centre, and gives the rectangle of the map. */
function finishTeams(teams, box) {
    for (const team of teams) {
        team.x = round(team.x);
        team.y = round(team.y);
        team.r = round(team.r);
        for (const project of team.projects) {
            project.x = round(project.x + team.x);
            project.y = round(project.y + team.y);
            project.r = round(project.r || 0);
        }
    }
    return {
        left: Math.round(box.left - MAP_MARGIN),
        top: Math.round(box.top - MAP_MARGIN),
        width: Math.ceil(box.right - box.left + 2 * MAP_MARGIN),
        height: Math.ceil(box.bottom - box.top + 2 * MAP_MARGIN),
    };
}

/**
 * Moves circles apart until no two of them are closer than `gap`. They first
 * move all together, away from their middle: the picture they make keeps its
 * shape. If that is not enough (two circles at the same place), the circles
 * that still overlap push each other.
 *
 * @param {{x: number, y: number, r: number}[]} circles
 * @param {number} gap
 */
export function spreadCircles(circles, gap) {
    let scale = 1;
    for (let i = 0; i < circles.length; i++) {
        for (let j = i + 1; j < circles.length; j++) {
            const distance = Math.hypot(circles[i].x - circles[j].x, circles[i].y - circles[j].y);
            if (distance > 1) {
                scale = Math.max(scale, (circles[i].r + circles[j].r + gap) / distance);
            }
        }
    }
    scale = Math.min(scale, MAX_SPREAD);
    if (scale > 1) {
        let x = 0;
        let y = 0;
        for (const circle of circles) {
            x += circle.x / circles.length;
            y += circle.y / circles.length;
        }
        for (const circle of circles) {
            circle.x = x + (circle.x - x) * scale;
            circle.y = y + (circle.y - y) * scale;
        }
    }
    for (let iteration = 0; iteration < 80; iteration++) {
        let hasMoved = false;
        for (let i = 0; i < circles.length; i++) {
            for (let j = i + 1; j < circles.length; j++) {
                const a = circles[i];
                const b = circles[j];
                let dx = b.x - a.x;
                let dy = b.y - a.y;
                let distance = Math.hypot(dx, dy);
                const missing = a.r + b.r + gap - distance;
                if (missing <= 0.05) {
                    continue;
                }
                if (distance < 0.01) {
                    // Same place: the second one goes to the right.
                    dx = 1;
                    dy = 0;
                    distance = 1;
                }
                a.x -= (dx / distance) * (missing / 2);
                a.y -= (dy / distance) * (missing / 2);
                b.x += (dx / distance) * (missing / 2);
                b.y += (dy / distance) * (missing / 2);
                hasMoved = true;
            }
        }
        if (!hasMoved) {
            break;
        }
    }
}

/**
 * Moves one circle out of the others, as little as possible: what happens to
 * a team that is dropped on another one.
 */
export function moveOut(circle, others, gap) {
    for (let iteration = 0; iteration < 40; iteration++) {
        let hasMoved = false;
        for (const other of others) {
            let dx = circle.x - other.x;
            let dy = circle.y - other.y;
            let distance = Math.hypot(dx, dy);
            const needed = circle.r + other.r + gap;
            if (distance >= needed - 0.05) {
                continue;
            }
            if (distance < 0.01) {
                dx = 1;
                dy = 0;
                distance = 1;
            }
            circle.x = other.x + (dx / distance) * needed;
            circle.y = other.y + (dy / distance) * needed;
            hasMoved = true;
        }
        if (!hasMoved) {
            break;
        }
    }
}

/** The teams that have no place yet go in a column, to the right of the others. */
function placeBeside(arranged, others) {
    if (!others.length) {
        return;
    }
    const box = boundingBox(arranged);
    const x = box.right + TEAM_GAP + Math.max(...others.map((team) => team.r));
    let y = box.top;
    for (const team of others) {
        team.x = x;
        team.y = y + team.r;
        y += 2 * team.r + TEAM_GAP / 2;
    }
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

// Half the height of a label or of the name of a team, on the screen. Both
// keep their size on the screen when the map is zoomed out: on the map, they
// are `scale` times bigger.
const LABEL_HALF_HEIGHT = 10.5;
const LABEL_SCALE = 1.25;
const LABEL_CLEARANCE = 10;
const LABEL_POSITIONS = [0.5, 0.4, 0.6, 0.3, 0.7, 0.22, 0.78];
const LABEL_OFFSETS = [0, 20, -20, 36, -36, 54, -54];
// Labels are flat: stacking two of them takes less room than putting them side
// by side. Shifts in heights of a label.
const LABEL_SHIFTS = [0, 1, -1];

/**
 * Chooses where the label of each arrow goes: on its arrow or right next to
 * it, where it hides the bubbles and the other labels the least. Sets `x` and
 * `y` on every arrow.
 *
 * @param {{ curve: Object, label: string }[]} arrows
 * @param {{x: number, y: number, r: number}[]} bubbles
 */
export function placeLabels(arrows, bubbles, scale = LABEL_SCALE) {
    const placed = [];
    const halfHeight = LABEL_HALF_HEIGHT * scale;
    for (const arrow of arrows) {
        const halfWidth = Math.min(5 + arrow.label.length * 3.05, 103) * scale;
        // A label is about as wide as three circles side by side.
        const spots = [-halfWidth + halfHeight, 0, halfWidth - halfHeight];
        const { start, end } = arrow.curve;
        const length = Math.hypot(end.x - start.x, end.y - start.y) || 1;
        const normal = { x: -(end.y - start.y) / length, y: (end.x - start.x) / length };
        let best = null;
        for (const position of LABEL_POSITIONS) {
            const onCurve = curvePoint(arrow.curve, position);
            for (const offset of LABEL_OFFSETS) {
                for (const shift of LABEL_SHIFTS) {
                    const x = onCurve.x + normal.x * offset;
                    const y = onCurve.y + normal.y * offset + shift * 2 * halfHeight;
                    let room = Infinity;
                    for (const spot of spots) {
                        for (const bubble of bubbles) {
                            room = Math.min(room, Math.hypot(bubble.x - (x + spot), bubble.y - y) - bubble.r - halfHeight);
                        }
                    }
                    for (const other of placed) {
                        const overlapX = halfWidth + other.halfWidth - Math.abs(other.x - x);
                        const overlapY = 2 * halfHeight - Math.abs(other.y - y);
                        if (overlapX > 0 && overlapY > 0) {
                            // Two labels on top of each other cannot be read: worse than the edge of a bubble.
                            room = Math.min(room, -3 * Math.min(overlapX, overlapY));
                        }
                    }
                    // Enough room is enough: then the nearest to the middle of the arrow wins.
                    const distance = Math.abs(offset) + Math.abs(shift) * 2 * halfHeight;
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

/**
 * The names of the teams, written on top of their circle, as small circles:
 * given to `placeLabels` with the bubbles, they keep the labels of the arrows
 * away from the names.
 */
export function teamNameCircles(teams, scale = LABEL_SCALE) {
    const circles = [];
    const r = LABEL_HALF_HEIGHT * scale;
    for (const team of teams) {
        const halfWidth = Math.min(21 + team.name.length * 3.05, 114) * scale;
        const count = Math.max(2, Math.ceil(halfWidth / r));
        for (let index = 0; index < count; index++) {
            circles.push({
                x: team.x - halfWidth + r + (index * 2 * (halfWidth - r)) / (count - 1),
                y: team.y - team.r,
                r,
            });
        }
    }
    return circles;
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
