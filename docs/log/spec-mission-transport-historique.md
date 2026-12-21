# Transport mission history

**Early constraints before landing deck support**

- **Not yet built or flown on Windows.** Run `tools\lance.ps1 -Build -NoLaunch` first.
- **Lunar Aire 1 is occupied in the current bank:** a static shuttle stands on its deck. Rows F1 and F2 depart from the regolith 68 m north. Row F3 needs a bank with a free pad.
- **Bank decks on moons are not landable:** contact uses the graded lunar surface only.

**2026-11-28**

- The original CPU-only review preceded the Windows build and native review.
- The original arrival rule accepted any touchdown within 45 m. It assumed the ramp stayed closed until the pilot pressed 5.

**2026-12-21**

- [Surveyed decks](../spec-mission-transport.md#arrival) now use their physical dimensions. Custom unmarked destinations retain the previous horizontal tolerance.
