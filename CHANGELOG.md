# Changelog

## 1.1.0 — local candidate

- Fix calendar and repeated alarm boundaries, preserve scheduled snooze during navigation, and carry sub-second active focus time over pauses.
- Batch OLED address commands, split distant dirty regions, and preserve retry state after display transfer errors. Improve focus progress and incomplete alarm input feedback.
- Keep active audio streams after a transient transport error, reject damaged resource streams independently, and retry unacknowledged bytes. Reduce repeated dashboard address lookup and bound reads and validity windows on weather refresh.
- Redraw eight travel scenes and four original rovers, refine six soundtrack loops, and pack the existing atlas format with a minimum-size parse.
- Add a product walkthrough, actual host-rendered OLED frames, a portable release test entry point, fault-injection coverage and baseline comparisons.

## 1.0.0 — retained local candidate

- Established the dual-MCU architecture, replacement media, build tools, host tests, and original hardware acceptance record. This snapshot remains a separate baseline; it does not establish electrical results for 1.1.0.

