# Mobile and tablet QA checklist

This checklist records manual device/browser evidence. A responsive CSS rule or successful production build is not a substitute for testing on real devices.

## Test matrix

Record the device, OS, browser/version, viewport size, date, tester and build SHA for every session.

- [ ] Small phone portrait (approximately 320–360 CSS px wide).
- [ ] Standard phone portrait (approximately 375–430 CSS px wide).
- [ ] Phone landscape, including keyboard-open state.
- [ ] Large phone / foldable outer display.
- [ ] Tablet portrait and landscape.
- [ ] Desktop browser at narrow and wide window sizes.

## Navigation and layout

- [ ] Mobile navigation opens, closes and closes after selecting a destination.
- [ ] Navigation overlay does not leave the page scroll-locked after closing.
- [ ] No horizontal page overflow at any tested width.
- [ ] Headings, cards, dialogs and tables remain readable without clipping.
- [ ] Primary actions remain visible and reachable with the on-screen keyboard open.
- [ ] Safe-area insets are respected around notches, rounded corners and home indicators.
- [ ] Fixed/sticky elements do not cover content or controls.
- [ ] Touch targets are comfortably usable and do not rely on hover.

## Core workflows

- [ ] Sign-in, sign-out and session-expiry flows.
- [ ] Project creation, navigation and editing.
- [ ] Asset listing, preview, upload and download.
- [ ] Auto Studio prompt entry, job progress, cancellation and error states.
- [ ] Final video playback and download.
- [ ] YouTube connection status and analytics views.
- [ ] Loading, empty, offline, permission-denied and server-error states.

## Accessibility and browser behavior

- [ ] Keyboard navigation and visible focus indicators.
- [ ] Screen-reader labels for icon-only controls.
- [ ] Text zoom and dynamic type do not hide actions.
- [ ] Color contrast remains sufficient in dark theme.
- [ ] Orientation changes preserve user input and job state.
- [ ] Browser back/forward navigation behaves correctly.
- [ ] No unexpected console errors, failed requests or mixed-content warnings.

## Evidence and sign-off

For each failed check, record a concise reproduction, expected behavior, actual behavior, device/browser and screenshot or issue link.

- Build commit SHA:
- Test date:
- Tester:
- Devices and browser versions:
- Passed checks:
- Failed checks / issue links:
- Retest commit and result:
- Release owner approval:

Do not mark this checklist complete from emulation alone. At least one current iOS device/browser and one current Android device/browser should be tested before public launch, alongside tablet and desktop coverage.
