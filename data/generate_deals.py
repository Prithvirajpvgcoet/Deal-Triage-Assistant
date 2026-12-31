"""Generate synthetic advertising deals and planted fault labels (v2 schema)."""

import json
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)

TODAY = date(2026, 12, 26)
FAULTS = ["healthy"] * 60 + [
    "high_floor",
    "low_bid_rate",
    "blocked_creative",
    "narrow_targeting",
] * 10
random.shuffle(FAULTS)

BUYERS = ["Acme Retail", "Nova Auto", "Apex Finance", "Lumina Media", "Pulse Health"]
DSPS = ["The Trade Desk", "DV360", "Amazon DSP", "Yahoo DSP", "MediaMath"]
PUBLISHERS = ["Daily Stream", "Metro News", "SportsGrid", "TechPulse", "StyleHub"]
OWNERS = ["Prithviraj", "Aarav", "Maya", "Elena"]

deals: dict[str, dict] = {}
labels: dict[str, str] = {}

for i, fault in enumerate(FAULTS, 1):
    deal_id = f"DEAL{i:03d}"
    elapsed, left = random.randint(5, 20), random.randint(1, 20)
    target = random.randrange(100_000, 2_000_000, 10_000)
    expected = target * elapsed / (elapsed + left)
    pace = random.uniform(0.95, 1.0) if fault == "healthy" else random.uniform(0.2, 0.7)

    deal_type = "PG" if random.random() < 0.35 else "PMP"
    buyer = random.choice(BUYERS)
    dsp = random.choice(DSPS)
    publisher = random.choice(PUBLISHERS)
    owner = random.choice(OWNERS)

    floor = round(random.uniform(1, 8), 2)
    # Some PMP deals clear at a CPM higher than the floor
    if deal_type == "PMP" and random.random() < 0.5:
        cpm = round(floor * random.uniform(1.05, 1.35), 2)
    else:
        cpm = floor

    avg_bid = round(floor * random.uniform(1.05, 1.4), 2)
    bid_rate = round(random.uniform(0.1, 0.4), 3)
    requests = random.randint(3, 8) * target
    creative = "approved"

    if fault == "high_floor":
        avg_bid = round(floor * random.uniform(0.5, 0.9), 2)
    elif fault == "low_bid_rate":
        bid_rate = round(random.uniform(0.005, 0.04), 3)
    elif fault == "blocked_creative":
        creative = "blocked"
    elif fault == "narrow_targeting":
        requests = int(target * random.uniform(0.3, 0.8))

    deals[deal_id] = {
        "deal_id": deal_id,
        "name": f"{buyer} · {publisher} ({deal_type})",
        "deal_type": deal_type,
        "buyer": buyer,
        "dsp": dsp,
        "publisher": publisher,
        "owner": owner,
        "start_date": str(TODAY - timedelta(days=elapsed)),
        "end_date": str(TODAY + timedelta(days=left)),
        "target": target,
        "delivered": int(expected * pace),
        "cpm": cpm,
        "floor": floor,
        "avg_bid": avg_bid,
        "bid_rate": bid_rate,
        "bid_requests": requests,
        "creative_status": creative,
    }
    labels[deal_id] = fault

# Hand-crafted edge cases
deals["DEAL101"] = {
    "deal_id": "DEAL101",
    "name": "Acme Retail · Metro News (PG)",
    "deal_type": "PG",
    "buyer": "Acme Retail",
    "dsp": "The Trade Desk",
    "publisher": "Metro News",
    "owner": "Prithviraj",
    "start_date": str(TODAY - timedelta(days=14)),
    "end_date": str(TODAY),  # ends today (0 days left)
    "target": 1_000_000,
    "delivered": 420_000,
    "cpm": 5.50,
    "floor": 5.50,
    "avg_bid": 3.80,
    "bid_rate": 0.18,
    "bid_requests": 4_000_000,
    "creative_status": "approved",
}
labels["DEAL101"] = "high_floor"

deals["DEAL102"] = {
    "deal_id": "DEAL102",
    "name": "Nova Auto · TechPulse (PMP)",
    "deal_type": "PMP",
    "buyer": "Nova Auto",
    "dsp": "DV360",
    "publisher": "TechPulse",
    "owner": "Maya",
    "start_date": str(TODAY),  # just started (0 days elapsed)
    "end_date": str(TODAY + timedelta(days=15)),
    "target": 500_000,
    "delivered": 0,
    "cpm": 3.45,
    "floor": 3.00,
    "avg_bid": 3.60,
    "bid_rate": 0.25,
    "bid_requests": 1_500_000,
    "creative_status": "approved",
}
labels["DEAL102"] = "healthy"

deals["DEAL103"] = {
    "deal_id": "DEAL103",
    "name": "Apex Finance · Daily Stream (PG)",
    "deal_type": "PG",
    "buyer": "Apex Finance",
    "dsp": "Amazon DSP",
    "publisher": "Daily Stream",
    "owner": "Aarav",
    "start_date": str(TODAY - timedelta(days=7)),
    "end_date": str(TODAY + timedelta(days=7)),
    "target": 800_000,
    "delivered": 0,  # zero delivery
    "cpm": 4.25,
    "floor": 4.25,
    "avg_bid": 4.80,
    "bid_rate": 0.22,
    "bid_requests": 3_200_000,
    "creative_status": "blocked",
}
labels["DEAL103"] = "blocked_creative"

out_dir = Path(__file__).resolve().parent
for name, obj in (("deals", deals), ("labels", labels)):
    with open(out_dir / f"{name}.json", "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)

print(f"Generated {len(deals)} deals and {len(labels)} labels in {out_dir}")
