# Limitations

- ERA5-Land is reanalysis at roughly 9 km resolution, not a station observation. Data begins in 2010 and this replay covers February 15 to July 15 each year.
- The heat-wave label applies IMD-style thresholds to grid cells. IMD's station and subdivision rule differs; the strongest early-to-mid-May 2026 spell is only weakly flagged.
- Climate normals use 11 years (2010–2020), so they are noisy. The 2024 conformal calibration uses one season of days, and neighbouring cells are correlated.
- The temperature-to-harm step rates in `config/harm.yaml` are planning assumptions, not measured health outcomes.
- Fleet size is a planning parameter. Unmet water is assumed to equal full demand because supply measurements are absent.
- PR-05 OSM population tags cover about 1% of villages. Where used, PR-05b WorldPop is a modelled 2020 estimate; it is not Census or 2026 observed population.
- Sensor placement is not included. This product replays past events; it is not a live emergency service.
- The audit hash chain reveals changes to recorded entries. It does not prevent changes or independently verify the underlying data.
