// The chart plans by whole days. A day is handled as an integer (number of
// days since 1970-01-01), which makes the geometry plain arithmetic and keeps
// it away from time zones and daylight saving changes.

const { DateTime } = luxon;
const DAY_MS = 86400000;

/** @param {luxon.DateTime} dt a date in the user's time zone */
export function dayNumber(dt) {
    return Math.floor(Date.UTC(dt.year, dt.month - 1, dt.day) / DAY_MS);
}

/** @returns {luxon.DateTime} the start of the day, in the user's time zone */
export function dayToDateTime(day) {
    const date = new Date(day * DAY_MS);
    return DateTime.local(date.getUTCFullYear(), date.getUTCMonth() + 1, date.getUTCDate());
}

/** @returns {string} "YYYY-MM-DD" */
export function dayToString(day) {
    return new Date(day * DAY_MS).toISOString().slice(0, 10);
}

/** @param {string} value "YYYY-MM-DD" */
export function stringToDay(value) {
    const [year, month, date] = value.split("-").map(Number);
    return Math.floor(Date.UTC(year, month - 1, date) / DAY_MS);
}

/** @returns {number} 0 for Monday ... 6 for Sunday (1970-01-01 was a Thursday) */
export function weekday(day) {
    return (((day + 3) % 7) + 7) % 7;
}

export function today() {
    return dayNumber(DateTime.local());
}
