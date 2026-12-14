import importlib.util
import os
import sys

import pandas as pd

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZB = os.path.expanduser("~/Dropbox/EFS/Etudes/2026_zb")
SORTIE = os.path.join(ICI, "data", "huff_influence")
os.makedirs(SORTIE, exist_ok=True)

os.chdir(ZB)
sys.path.insert(0, os.path.join(ZB, "scripts"))
spec = importlib.util.spec_from_file_location(
    "huff_influence", os.path.join(ZB, "scripts", "15_carte_huff_influence.py"))
hi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hi)
C = hi.C

dom, n_mdd, gdf_hors, mdd_full, top_mdd, pop_hors, pop_tot, part_rural = hi.calculer()

base = [hi.TAB20[i % 20] for i in range(n_mdd)]
perm = hi.np.random.default_rng(0).permutation(n_mdd)
dom["couleur"] = dom["mdd_idx"].map({i: base[perm[i]] for i in range(n_mdd)})
dom.to_parquet(os.path.join(SORTIE, "dominante.parquet"), index=False)
pd.DataFrame({"h_agg": gdf_hors["h_agg"]}).to_parquet(
    os.path.join(SORTIE, "hors.parquet"), index=False)

m = pd.read_parquet(C.F_MDD, columns=["lat", "lon", "n_plas_annuel", "lib_ens"])
m["nom_court"] = m["lib_ens"].map(C.nom_court_mdd)
m["top"] = m["n_plas_annuel"].rank(ascending=False, method="first") <= 6
m[["lon", "lat", "nom_court", "top"]].to_parquet(os.path.join(SORTIE, "mdd.parquet"), index=False)
print(SORTIE, f"hors bassin {pop_hors / 1e6:.2f} M ({pop_hors / pop_tot:.1%}), "
      f"rural {part_rural:.1%}, {n_mdd} MDD plasma")
