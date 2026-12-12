// Hand-authored values for a UI demonstration. These are not venue observations.
// Never replace these values with live data without a separately approved data pipeline.
window.CrossVenueStudyData = {
  record_origin: "synthetic_fixture",
  pairStatus: "conditional",
  event: {
    label: "December 2026 US Core CPI YoY",
    source: "U.S. Bureau of Labor Statistics (BLS)",
    releaseAt: "2027-01-13T13:30:00Z",
    kalshiCutoffAt: "2027-01-13T13:25:00Z",
    polymarketUrl: "https://polymarket.com/event/core-cpi-yoy-december-2026",
    kalshiUrl: "https://kalshi.com/markets/kxcpicoreyoy/core-inflation/kxcpicoreyoy-26dec",
    kalshiContract: "Above 2.8%",
    polymarketOutcomes: ["2.9%", "3.0%", "3.1%", "3.2%", "≥3.3%"],
  },
  snapshots: [
    {
      id: "synthetic-1",
      record_origin: "synthetic_fixture",
      label: "Snapshot 1",
      observedAt: "2026-12-11T14:00:00Z",
      kalshiAt: "2026-12-11T14:00:02Z",
      polymarket: [
        { outcome: "2.9%", bid: 0.10, ask: 0.12 },
        { outcome: "3.0%", bid: 0.14, ask: 0.16 },
        { outcome: "3.1%", bid: 0.12, ask: 0.14 },
        { outcome: "3.2%", bid: 0.07, ask: 0.09 },
        { outcome: "≥3.3%", bid: 0.05, ask: 0.07 },
      ],
      kalshi: { bid: 0.49, ask: 0.55 },
    },
    {
      id: "synthetic-2",
      record_origin: "synthetic_fixture",
      label: "Snapshot 2",
      observedAt: "2026-12-11T14:01:00Z",
      kalshiAt: "2026-12-11T14:01:01Z",
      polymarket: [
        { outcome: "2.9%", bid: 0.11, ask: 0.13 },
        { outcome: "3.0%", bid: 0.15, ask: 0.17 },
        { outcome: "3.1%", bid: 0.12, ask: 0.14 },
        { outcome: "3.2%", bid: 0.08, ask: 0.10 },
        { outcome: "≥3.3%", bid: 0.05, ask: 0.07 },
      ],
      kalshi: { bid: 0.50, ask: 0.54 },
    },
    {
      id: "synthetic-3",
      record_origin: "synthetic_fixture",
      label: "Snapshot 3",
      observedAt: "2026-12-11T14:02:00Z",
      kalshiAt: "2026-12-11T14:02:03Z",
      polymarket: [
        { outcome: "2.9%", bid: 0.10, ask: 0.12 },
        { outcome: "3.0%", bid: 0.14, ask: 0.16 },
        { outcome: "3.1%", bid: 0.13, ask: 0.15 },
        { outcome: "3.2%", bid: 0.09, ask: 0.11 },
        { outcome: "≥3.3%", bid: 0.05, ask: 0.07 },
      ],
      kalshi: { bid: 0.52, ask: 0.56 },
    },
  ],
};
