# Design system

The semantic color group contains primary, on-primary, secondary, background, surface, text, focus and status roles. A client primary is normalized from three- or six-digit HEX. The on-primary foreground is chosen by measured contrast. Light, dark and high-contrast themes share the same role names. RGB and HSL conversion and palette harmonies are deterministic.

Typography provides caption through H1, body and display stacks, weights, line heights, tracking and reading measure. Built-in font stacks use installed fallbacks. Language coverage and brand font licenses require project evidence. The design system also supplies spacing, borders, elevation, easing, durations and compact/medium/wide breakpoints.

The token validator enforces known roles, increasing scales, readable declared text pairs, compatible motion and size bounds. Layout validation checks navigation identities, component focus states and token references. JSON contains the full system. CSS exports the safe subset used by local previews, including colors, sizes, spacing, corner radius and reading measure.

For a revision, provide a validated approved package, an existing scalar path, the replacement value and feedback. The tool deep-copies the source, applies the one change, validates the result and records old/new values plus content fingerprints. The approved primary and original branding digests participate in validation. Persist approved packages with a host project, provenance and expected version. To roll back, read the desired retained design version and save it as a new current version.
