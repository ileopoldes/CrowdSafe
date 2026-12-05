"""P4: what does human scatter do to the number of people incapacitated by smoke?

Why it matters: FDS+Evac stops every agent at FED = 1 (FED: fractional effective dose of
toxic gas). pyFDS-Evac can draw a personal threshold per agent, log-normal with sigma 0.94,
but draws it independently of how fast that person walks. Here we also let walking speed
vary, and let slow walkers be the more susceptible ones (age, illness, disability).

Set-up: a smoke-filled route with a constant dose rate. D is the dose a median person
picks up on it. No crowding, pure probability, one million people per case.
The speed scatter (0.25) and the correlation (0.5) are ASSUMPTIONS to show the effect;
finding data for them is an open task.
"""
import numpy as np

from common import save

SIGMA_THRESHOLD = 0.94  # pyFDS-Evac default (its docs: fitted to NIST TN 1797 fractions)
SIGMA_SPEED = 0.25      # assumption
RHO = 0.5               # assumption

if __name__ == "__main__":
    rng = np.random.default_rng(1)
    z1, z2 = rng.standard_normal((2, 1_000_000))
    threshold = np.exp(SIGMA_THRESHOLD * z1)
    rows = []
    for d in (0.1, 0.2, 0.3, 0.5, 0.8, 1.2):
        dose_ind = d * np.exp(-SIGMA_SPEED * z2)  # slower -> longer in smoke -> more dose
        dose_cor = d * np.exp(-SIGMA_SPEED * (RHO * z1 + np.sqrt(1 - RHO**2) * z2))
        per1000 = lambda hit: round(1000 * float(np.mean(hit)), 1)
        row = {
            "median_dose": d,
            "everyone_identical": 1000.0 if d >= 1 else 0.0,
            "threshold_scatter": per1000(d >= threshold),
            "plus_speed_scatter": per1000(dose_ind >= threshold),
            "plus_correlation": per1000(dose_cor >= threshold),
        }
        rows.append(row)
        print(row)
    # Runs needed before "it never happened" means anything: exact 95 % upper bound
    runs = [{"runs_with_zero_events": n, "true_probability_could_still_be_up_to_pct":
             round(100 * (1 - 0.05 ** (1 / n)), 2)} for n in (10, 30, 100, 300, 1000, 3000)]
    for r in runs:
        print(r)
    save("p4_scatter", {"unit": "incapacitated per 1000 people", "sigma_speed_assumed": SIGMA_SPEED,
                        "rho_assumed": RHO, "rows": rows, "runs_needed": runs})
