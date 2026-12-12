"""Low-overhead CloudWatch-calibrated energy estimate."""
from dataclasses import dataclass


@dataclass(frozen=True)
class EnergyEstimate:
    energy_kwh: float
    source: str
    confidence: str


def estimate_from_cpu(power_idle_w: float, power_peak_w: float,
                      cpu_percent: float, duration_seconds: float,
                      pue: float = 1.04) -> EnergyEstimate:
    if not 0 <= cpu_percent <= 100 or duration_seconds < 0:
        raise ValueError("CPU utilization must be 0..100 and duration non-negative")
    if power_idle_w < 0 or power_peak_w < power_idle_w or pue < 1:
        raise ValueError("invalid power calibration")
    watts = power_idle_w + (power_peak_w - power_idle_w) * cpu_percent / 100
    kwh = watts * duration_seconds / 3_600_000 * pue
    return EnergyEstimate(round(kwh, 9), "CloudWatch-calibrated estimate", "modeled")
