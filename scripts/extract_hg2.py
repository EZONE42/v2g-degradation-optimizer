"""Luh & Blank 2024 (DOI 10.35097/1969) EOC v2 → 셀별 점검 용량 표 hg2_checkups.csv
점검(CHECKUP_RT, cyc_condition=2) 방전 행의 cap_aged_est_Ah를 용량으로 사용, 첫 점검 대비 SOH 계산"""
import sys, re, glob
from pathlib import Path
import pandas as pd
if len(sys.argv) < 2:
    sys.exit("사용법: python extract_hg2.py <cell_eocv2 압축 해제 폴더> [출력 csv, 기본값 hg2_checkups.csv]\n"
             "원본 데이터: Luh & Blank 2024, DOI 10.35097/1969 (cell_eocv2_P*.csv 파일들)")
src = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_name("hg2_checkups.csv")
files = sorted(glob.glob(str(src / "cell_eocv2_P*.csv")))
if not files:
    sys.exit(f"'{src}' 폴더에서 cell_eocv2_P*.csv 파일을 찾지 못했습니다.")
rows = []
for f in files:
    m = re.search(r"P(\d{3})_(\d)", f); pid, rep = int(m.group(1)), int(m.group(2))
    if pid == 0: continue                      # P000 = 예비·참조 셀
    e = pd.read_csv(f, sep=";")
    op = e[e.cyc_condition == 1]
    cond = e[e.age_type > 0]
    if cond.empty: continue
    o = cond.iloc[-1]                          # 조건(age_*)은 셀마다 고정
    if op.empty: op = cond
    cu = e[(e.cyc_condition == 2) & (e.cyc_charged == 0)].dropna(subset=["cap_aged_est_Ah"])
    if len(cu) < 2: continue
    t0, c0 = cu.timestamp_s.iloc[0], cu.cap_aged_est_Ah.iloc[0]
    for _, r in cu.iterrows():
        rows.append({"pid": pid, "rep": rep, "age_type": int(o.age_type), "T": int(o.age_temp),
                     "soc_cal": int(o.age_soc), "v_max": float(op.v_max_target_V.max()), "v_min": float(op.v_min_target_V.min()),
                     "c_chg": float(o.age_chg_rate), "c_dis": float(o.age_dischg_rate), "profile": int(o.age_profile),
                     "days": (r.timestamp_s - t0) / 86400, "cap_Ah": r.cap_aged_est_Ah,
                     "soh": r.cap_aged_est_Ah / c0, "efc": r.total_q_dischg_cyc_OT_Ah / 3.0, "cu": int(r.num_cycles_checkup)})
df = pd.DataFrame(rows); df.to_csv(out, index=False)
print(df.groupby("age_type").pid.nunique(), len(df), "rows", df.groupby(["pid", "rep"]).ngroups, "cells")
