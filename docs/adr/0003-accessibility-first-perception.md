# ADR-0003: Accessibility tree first, screenshots second, OCR third

Status: accepted (2026-12-16)

## Decision
The observation sent to the model is the UI Automation tree of the target window (numbered elements with role,
name, value, centre). A downscaled screenshot with numbered marks (set-of-marks) is attached only when the request
is visual, the tree is sparse, the app is canvas-heavy, or the model asks. Windows OCR is the fallback for
inaccessible content. Continuous video is not used by default.

## Consequences
+ Precise targeting by element id, far fewer tokens, verification through UIA values.
+ Cost: video/frames dominate cloud spend (research §19); this is the main cost lever.
- Some apps expose poor trees; the screenshot/OCR path covers them. Live-video mode may be added for realtime sessions.
