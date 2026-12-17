"""Preset synthetic demand scenarios (vehicles/hour per approach: N, S, E, W), one row per interval."""

SCENARIOS = {
    "balanced": {"label": "Balanced demand", "demand": [[400, 400, 400, 400]] * 4},
    "ns_heavy": {"label": "North-South heavy", "demand": [[700, 650, 200, 180]] * 4},
    "ew_heavy": {"label": "East-West heavy", "demand": [[200, 180, 700, 650]] * 4},
    "shifting_peak": {"label": "Shifting peak (NS to EW)", "demand": [
        [750, 680, 200, 180], [620, 560, 330, 300], [330, 300, 620, 560], [200, 180, 750, 680]]},
    "rush_hour": {"label": "Rush hour surge", "demand": [
        [350, 300, 300, 280], [700, 600, 500, 450], [750, 650, 550, 500], [400, 350, 350, 300]]},
    "light": {"label": "Light night traffic", "demand": [[90, 80, 60, 50]] * 4},
    "uneven": {"label": "Highly uneven", "demand": [[900, 100, 40, 20]] * 4},
    "zero": {"label": "Zero traffic", "demand": [[0, 0, 0, 0]] * 4},
}
