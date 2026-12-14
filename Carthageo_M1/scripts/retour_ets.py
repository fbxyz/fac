import json
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from lifelines import AalenJohansenFitter

ETUDE = Path("/home/florian/Dropbox/EFS/Etudes/2026_vol_plas")
os.chdir(ETUDE)
sys.path.insert(0, str(ETUDE))
from src.utils import DI_ABO_ALLOWED

warnings.filterwarnings("ignore")
SORTIE = Path(__file__).resolve().parents[1] / "data" / "retour_ets.json"
DROM = ["MART", "LROI", "GUAD", "GUYA"]
AN = 2024

df = pd.read_parquet("data_new/df_all.parquet",
                     columns=["id_donneur", "date_don", "type_don_agg", "abo", "code_ets_c", "sexe",
                              "age_donneur"])
df = df[df["date_don"] < "2026-01-01"].copy()
df["id_donneur"] = df["id_donneur"].astype(str)
df = df[df["abo"].isin(DI_ABO_ALLOWED)]
plas = df.loc[df["type_don_agg"] == "PLAS", ["id_donneur", "date_don"]].rename(
    columns={"date_don": "date_plas"})


def ids_excl(path, codes):
    ant = pd.read_parquet(path)
    ant["id_donneur"] = ant["id_donneur"].astype(str)
    if codes is not None:
        ant = ant[ant["Code Antécédent CI"].astype(str).str.strip().isin(codes)]
    ant = ant[ant["id_donneur"].isin(plas["id_donneur"].unique())]
    m = plas.merge(ant[["id_donneur", "date_don"]].rename(columns={"date_don": "date_ci"}),
                   on="id_donneur")
    m["delta"] = (m["date_plas"] - m["date_ci"]).dt.days.abs()
    return set(m.loc[m["delta"] <= 180, "id_donneur"].unique())


EX = (ids_excl("data_new/donneur_antecedent.parquet", None)
      | ids_excl("data_new/donneur_antecedent_all_di.parquet", {"AN02"}))
pop = df[~df["id_donneur"].isin(EX) & ~df["code_ets_c"].isin(DROM) & df["code_ets_c"].notna()]
pop = pop[pop["type_don_agg"].isin(["ST", "PLAS"])]
anciens = pop[(pop["type_don_agg"] == "PLAS") & (pop["date_don"] < f"{AN}-01-01")]["id_donneur"].unique()
nouv = pop[(pop["type_don_agg"] == "PLAS") & (pop["date_don"].dt.year == AN)
           & ~pop["id_donneur"].isin(anciens)].sort_values("date_don")
premier = nouv.groupby("id_donneur").agg(date_entree=("date_don", "min"),
                                         ets=("code_ets_c", "first"), sexe=("sexe", "first"),
                                         age=("age_donneur", "first")).reset_index()
premier["date_m12"] = premier["date_entree"] + pd.Timedelta(days=365)
suivi = pop.merge(premier[["id_donneur", "date_entree", "date_m12"]], on="id_donneur")
suivi = suivi[(suivi["date_don"] > suivi["date_entree"]) & (suivi["date_don"] <= suivi["date_m12"])].copy()
suivi["delai"] = (suivi["date_don"] - suivi["date_entree"]).dt.days
d_st = suivi[suivi["type_don_agg"] == "ST"].groupby("id_donneur")["delai"].min().rename("d_st")
d_pl = suivi[suivi["type_don_agg"] == "PLAS"].groupby("id_donneur")["delai"].min().rename("d_pl")
coh = premier.merge(d_st, on="id_donneur", how="left").merge(d_pl, on="id_donneur", how="left")
INF = 10 ** 6
ds, dp = coh["d_st"].fillna(INF), coh["d_pl"].fillna(INF)
t = np.minimum(ds, dp)
coh["event"] = np.where(t >= INF, 0, np.where(ds <= dp, 1, 2)).astype(int)
coh["duree"] = np.where(coh["event"] == 0, 365, t).astype(float)
coh["etat"] = np.select(
    [coh["d_st"].isna() & coh["d_pl"].isna(), coh["d_st"].notna() & coh["d_pl"].notna(),
     coh["d_st"].notna()],
    ["aucun", "les_deux", "sang_total"], default="plasma")
coh["tranche"] = pd.cut(coh["age"], [0, 25, 35, 45, 55, 200], right=False,
                        labels=["18-24", "25-34", "35-44", "45-54", "55 et plus"])
coh["strate"] = coh["tranche"].astype(str) + "_" + coh["sexe"].astype(str)
print("cohorte :", len(coh), "âge ou sexe manquant :",
      int((coh["tranche"].isna() | coh["sexe"].isna()).sum()))
print(coh["sexe"].value_counts(dropna=False).to_dict())
POIDS = coh["strate"].value_counts(normalize=True)

GRID = np.arange(0, 366)


def cif(sub, cause):
    ajf = AalenJohansenFitter(calculate_variance=False, seed=0)
    ajf.fit(sub["duree"].values, sub["event"].values, event_of_interest=cause)
    c = ajf.cumulative_density_.iloc[:, 0]
    c = c.reindex(c.index.union(GRID)).ffill().reindex(GRID).fillna(0)
    return [round(100 * v, 2) for v in c.values]


def cif_std(sub, cause):
    tot, w_tot = np.zeros(len(GRID)), 0.0
    for strate, w in POIDS.items():
        ss = sub[sub["strate"] == strate]
        if len(ss) == 0:
            continue
        tot += w * np.array(cif(ss, cause))
        w_tot += w
    return [round(v / w_tot, 2) for v in tot]


res = {"grid": GRID.tolist(), "annee": AN, "groupes": {},
       "strates": {k: round(100 * v, 2) for k, v in POIDS.items()}}
for nom, sub in [("France", coh)] + list(coh.groupby("ets")):
    res["groupes"][nom] = {
        "n": int(len(sub)), "st": cif(sub, 1), "pl": cif(sub, 2),
        "st_std": cif_std(sub, 1), "pl_std": cif_std(sub, 2),
        "femmes": round(100 * (sub["sexe"] == "F").mean(), 1),
        "age_moyen": round(float(sub["age"].mean()), 1),
        "etat": {k: round(100 * v, 2) for k, v in sub["etat"].value_counts(normalize=True).items()},
    }
    g = res["groupes"][nom]
    print(f"{nom:7s} n={g['n']:6d} ST={g['st'][365]:5.1f}/{g['st_std'][365]:5.1f} "
          f"PL={g['pl'][365]:5.1f}/{g['pl_std'][365]:5.1f} F={g['femmes']} âge={g['age_moyen']}")
SORTIE.write_text(json.dumps(res))
print("écrit :", SORTIE)
