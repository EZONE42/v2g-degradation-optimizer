# Data Provenance and Schema

This directory contains curated datasets used for scheduling, temperature modeling, and battery degradation calibration.

## 1. Datasets Overview

| Filename | Description | Source / Provenance | Format & Coverage |
|---|---|---|---|
| `smp_kpx_hourly_2025-01-01_2026-09-30.csv` | KPX hourly System Marginal Price (SMP, Mainland) | Korea Power Exchange ([KPX EPSIS](https://epsis.kpx.or.kr)) | Hourly KRW/kWh, 2025-01-01 ~ 2026-09-30 |
| `temp_icheon_asos203_hourly_2024_2025.csv` | Hourly ambient temperature at Icheon | Korea Meteorological Administration ([KMA ASOS Station 203](https://data.kma.go.kr)) | Hourly °C, 2024-01-01 ~ 2025-12-31 |
| `hg2_checkups_luh_blank_2024.csv` | LG INR18650HG2 228-cell checkup capacity & SOH | Luh & Blank (2024), *Sci. Data* 11, [10.1038/s41597-024-03831-x](https://doi.org/10.1038/s41597-024-03831-x) | Extracted via `scripts/extract_hg2.py` |

---

## 2. File Schemas

### `smp_kpx_hourly_2025-01-01_2026-09-30.csv`
- `구분`: Market area indicator (e.g., `육지` for mainland).
- `기간`: Date in `YYYY/MM/DD` format.
- `01시` to `24시`: Hourly SMP values in KRW/kWh. (Note: `01시` denotes the interval 00:00–01:00).

### `temp_icheon_asos203_hourly_2024_2025.csv`
- `지점`: Station ID (203 = Icheon).
- `일시`: Timestamp in `YYYY-MM-DD HH:MM`.
- `기온(°C)`: Ambient dry-bulb temperature in degrees Celsius.

### `hg2_checkups_luh_blank_2024.csv`
- `pid`, `rep`: Cell sample ID and repetition.
- `age_type`: Aging mode (`1` = calendar aging, `2` = cycling aging).
- `T`: Ambient testing temperature (°C: 0, 10, 25, 40).
- `soc_cal`: Calendar aging resting SOC (%).
- `v_max`, `v_min`: Cycling upper and lower voltage limits.
- `c_chg`, `c_dis`: Charge and discharge C-rates.
- `days`: Cumulative testing elapsed days.
- `cap_Ah`: Measured residual capacity (Ah).
- `soh`: State of Health relative to initial checkup ($C / C_0$).
- `efc`: Equivalent Full Cycles ($\Delta Q / 3.0\text{ Ah}$).
- `cu`: Checkup index sequence.

---

## 3. Data Integrity & Ingestion Pipeline
All files are loaded and strictly validated in `v2g_optimizer/data.py`:
- Date coverage and continuous day sequence are verified.
- Linear interpolation is applied for exact half-hour dispatch simulation time grids.
- Verification tests are enforced automatically in `tests/test_inputs.py`.
