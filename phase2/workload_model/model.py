from dataclasses import dataclass


@dataclass(frozen=True)
class WorkloadSpec:
    workload_id: str
    release_slot: int
    duration_slots: int
    deadline_slot: int
    average_power_w: float
    flexible: bool = True

    def validate(self):
        if not self.workload_id:
            raise ValueError("workload_id is required")
        if self.release_slot < 0 or self.duration_slots < 1:
            raise ValueError("release_slot must be >= 0 and duration_slots >= 1")
        if self.deadline_slot < self.release_slot + self.duration_slots:
            raise ValueError("deadline must allow at least one complete execution")
        if self.average_power_w <= 0:
            raise ValueError("average_power_w must be positive")
        return self
