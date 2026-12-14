from pathlib import Path

import numpy as np
import pandas as pd
from pyogrio import read_dataframe

B = Path("/home/florian/Dropbox/EFS/Etudes/2026_FDEP")
SORTIE = Path(__file__).resolve().parents[1] / "data" / "ig_age_dep.parquet"
IG_2025 = Path("/home/florian/Dropbox/EFS/Presentations/geomatique/ressources/dep_ig.geoparquet")
TRANCHES = ["18-24", "25-39", "40-54", "55-64", "65-70"]

car = pd.read_parquet(B / "IG" / "carreau_ig.output", columns=["idcar_200m", "dep", "pop_18_70"])
ages = read_dataframe(B / "Filosofi2021_carreaux_200m_gpkg" / "carreaux_200m_met.gpkg",
                      columns=["idcar_200m", "ind_18_24", "ind_25_39", "ind_40_54",
                               "ind_55_64", "ind_65_79"], read_geometry=False)
ages["ind_65_70"] = ages["ind_65_79"] * 6 / 15
brut = ["ind_18_24", "ind_25_39", "ind_40_54", "ind_55_64", "ind_65_70"]
car = car.merge(ages[["idcar_200m"] + brut], on="idcar_200m", how="left")
tot = car[brut].sum(axis=1)
f = np.where(tot > 0, car["pop_18_70"] / tot, 0.0)
for c, tr in zip(brut, TRANCHES):
    car[tr] = car[c] * f
pa = car.groupby("dep")[TRANCHES].sum()
ref = pd.read_parquet(IG_2025, columns=["cod_geo", "pop_18_70", "nb_donneurs_st"])
ref = ref.drop_duplicates("cod_geo").set_index("cod_geo")
ref = ref[ref.index.isin(pa.index)]
pa = pa.loc[ref.index].div(pa.loc[ref.index].sum(axis=1), axis=0).mul(ref["pop_18_70"], axis=0)

don = pd.read_parquet(B / "IG" / "donneur_ig.output", columns=["id_donneur", "edition", "idcar_200m"])
don = don[don["edition"] == 2025].merge(car[["idcar_200m", "dep"]], on="idcar_200m", how="inner")
g = pd.read_parquet(B / "IG" / "g_donneur_ig.output",
                    columns=["id_don", "id_donneur", "edition", "type_don_agg", "date_don"])
g = g[(g["type_don_agg"] == "ST") & g["edition"].isin([2025])]
a = pd.read_parquet(B / "IG" / "age_don_st_2023_2025.parquet")
a["id_don"] = a["id_don"].astype(str)
g["id_don"] = g["id_don"].astype(str)
g = g.merge(a, on="id_don", how="left")
age_da = (g.sort_values("date_don").dropna(subset=["age_donneur"])
          .drop_duplicates(["id_donneur", "edition"])[["id_donneur", "edition", "age_donneur"]])
don = don.merge(age_da, on=["id_donneur", "edition"], how="left")
don["tranche"] = pd.cut(don["age_donneur"], [18, 25, 40, 55, 65, 71], right=False,
                        labels=TRANCHES)

obs = ref["nb_donneurs_st"]
o = don.dropna(subset=["tranche"]).groupby(["dep", "tranche"], observed=False).size().unstack()
o = o.loc[ref.index, TRANCHES]
o = o.mul(obs / o.sum(axis=1), axis=0)
taux = o / pa.loc[o.index]
w = pa.sum() / pa.values.sum()
res = pd.DataFrame({
    "ig_brut": 100 * obs / pa.loc[obs.index].sum(axis=1),
    "ig_std": 100 * (taux * w).sum(axis=1),
    "part_18_39": 100 * pa[["18-24", "25-39"]].sum(axis=1) / pa.sum(axis=1),
}).rename_axis("dep").reset_index()
res["ecart"] = res["ig_std"] / res["ig_brut"] - 1
nat = 100 * obs.sum() / pa.values.sum()
print(f"IG national 2025 : {nat:.2f} %, {len(res)} départements")
print(res.sort_values("ecart").round(3).head(8).to_string())
print(res.sort_values("ecart").round(3).tail(8).to_string())
res.to_parquet(SORTIE, index=False)
nat_age = (100 * o.sum() / pa.sum()).rename("ig").reset_index()
nat_age.to_csv(SORTIE.with_name("ig_age_national.csv"), index=False)
print(nat_age.round(2).to_string())
print("écrit :", SORTIE)
