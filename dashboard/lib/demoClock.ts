/**
 * Sample data is off unless SAMPLE_DATA=1 is set when the dashboard starts.
 * - Off (default): the dashboard shows only live Zuzi reports, and "now" is the real time.
 * - On: the synthetic seed reports in data/ come back, with a fixed "now" so the
 *   Act now queue shows the same hours left every time.
 */
export const SHOW_SAMPLE = process.env.SAMPLE_DATA === "1";

export const SAMPLE_NOW = new Date("2026-11-28T08:00:00+02:00");

export const demoNow = (): Date => (SHOW_SAMPLE ? SAMPLE_NOW : new Date());
