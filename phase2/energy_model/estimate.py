"""Transparent energy estimates used when telemetry is unavailable."""


def estimate_energy_kwh(average_power_w: float, duration_hours: float) -> float:
    if average_power_w < 0 or duration_hours < 0:
        raise ValueError("power and duration must be non-negative")
    return average_power_w * duration_hours / 1000.0


def estimate_emissions_g(energy_kwh: float, intensity_g_per_kwh: float) -> float:
    if energy_kwh < 0 or intensity_g_per_kwh < 0:
        raise ValueError("energy and intensity must be non-negative")
    return energy_kwh * intensity_g_per_kwh
