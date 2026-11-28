"""Entrenamiento IA (RandomForest y MLP), validación, Monte Carlo y figuras 300 dpi."""
import os
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa
from sklearn.base import clone
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_predict, train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from core.motor import evaluar_vector

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDAS = {
    "datos": os.path.join(ROOT_DIR, "salidas", "datos"),
    "figuras": os.path.join(ROOT_DIR, "salidas", "figuras"),
    "modelo": os.path.join(ROOT_DIR, "salidas", "modelo"),
}
for _d in SALIDAS.values():
    os.makedirs(_d, exist_ok=True)

FEATS = ["NF", "a_max", "P_col", "B", "n_pil", "E_s"]
TARGETS = ["Q_adm_sis_grupo_tnf", "rho_t_mm"]
RANGOS = {
    "NF": (0.5, 4.0), "a_max": (0.25, 0.55), "P_col": (60.0, 160.0),
    "B": (0.35, 0.65), "n_pil": (1, 4), "E_s": (30.0, 80.0),
}

plt.rcParams.update({
    "font.family": "Arial", "font.size": 9, "axes.edgecolor": "black",
    "axes.grid": True, "grid.color": "0.85", "grid.linestyle": "-",
    "grid.linewidth": 0.5, "savefig.dpi": 300,
})


def entrenar_todo(proy, n_muestras=3000, capas_mlp=(64, 64), n_arboles=400, seed=42, cb=None):
    """Genera dataset sobre el proyecto activo, entrena RF y MLP, valida y guarda artefactos."""
    def log(pct, msg):
        if cb:
            cb(pct, msg)

    rng = np.random.default_rng(int(seed))
    n = int(n_muestras)
    log(8, f"Generando {n} escenarios geotécnicos sobre el sondeo activo...")
    X = np.column_stack([
        rng.uniform(0.5, 4.0, n),
        rng.uniform(0.25, 0.55, n),
        rng.uniform(60.0, 160.0, n),
        rng.uniform(0.35, 0.65, n),
        rng.integers(1, 5, n).astype(float),
        rng.uniform(30.0, 80.0, n),
    ])

    ev_list = [evaluar_vector(proy, *row, regimen="sismico")["resumen"] for row in X]
    Y = np.array([[r["Q_adm_sis_grupo"], r["rho_t_mm"]] for r in ev_list])
    fsl_arr = np.array([r["fsl_min"] for r in ev_list])

    df = pd.DataFrame(X, columns=FEATS)
    df[TARGETS] = Y
    df["FSL_min"] = fsl_arr
    df.to_csv(os.path.join(SALIDAS["datos"], "dataset_geotecnico.csv"), index=False)

    Xtr, Xte, Ytr, Yte = train_test_split(X, Y, test_size=0.2, random_state=int(seed))
    modelos = {
        "RandomForest": TransformedTargetRegressor(
            regressor=Pipeline([("sc", StandardScaler()),
                                ("m", RandomForestRegressor(n_estimators=int(n_arboles), random_state=int(seed), n_jobs=-1))]),
            transformer=StandardScaler(),
        ),
        "MLP": TransformedTargetRegressor(
            regressor=Pipeline([("sc", StandardScaler()),
                                ("m", MLPRegressor(hidden_layer_sizes=tuple(capas_mlp), max_iter=3000,
                                                   alpha=1e-4, learning_rate_init=1e-3, random_state=int(seed)))]),
            transformer=StandardScaler(),
        ),
    }

    kf = KFold(5, shuffle=True, random_state=int(seed))
    rows, preds = [], {}
    pasos = [("RandomForest", 32), ("MLP", 60)]
    for nom, pct in pasos:
        mdl = modelos[nom]
        log(pct, f"Entrenando {nom} y validación cruzada 5-fold...")
        mdl.fit(Xtr, Ytr)
        P = mdl.predict(Xte)
        preds[nom] = P
        Pcv = cross_val_predict(clone(mdl), X, Y, cv=kf)
        for j, t in enumerate(TARGETS):
            rows.append({
                "Modelo": nom, "Salida": t,
                "R2": r2_score(Yte[:, j], P[:, j]),
                "RMSE": mean_squared_error(Yte[:, j], P[:, j]) ** 0.5,
                "MAE": mean_absolute_error(Yte[:, j], P[:, j]),
                "R2_cv5": r2_score(Y[:, j], Pcv[:, j]),
            })

    met = pd.DataFrame(rows).round(4)
    met.to_csv(os.path.join(SALIDAS["datos"], "metricas_modelos.csv"), index=False)
    mejor = met.groupby("Modelo")["R2"].mean().idxmax()
    best = modelos[mejor]

    log(78, f"Calculando importancia por permutación (mejor modelo: {mejor})...")
    P_best = preds[mejor]
    rngp = np.random.default_rng(0)
    base_r2 = [r2_score(Yte[:, j], P_best[:, j]) for j in range(2)]
    imp = np.zeros((len(FEATS), 2, 10))
    for f_i in range(len(FEATS)):
        for k in range(10):
            Xp = Xte.copy()
            Xp[:, f_i] = rngp.permutation(Xp[:, f_i])
            Pp = best.predict(Xp)
            imp[f_i, :, k] = [base_r2[j] - r2_score(Yte[:, j], Pp[:, j]) for j in range(2)]

    imp_df = pd.DataFrame({
        "Variable": FEATS,
        "Imp_Q_adm_sis_grupo": imp[:, 0].mean(1),
        "Imp_rho_t": imp[:, 1].mean(1),
        "Std_Q": imp[:, 0].std(1),
        "Std_R": imp[:, 1].std(1),
    }).round(4)
    imp_df[["Variable", "Imp_Q_adm_sis_grupo", "Imp_rho_t"]].to_csv(
        os.path.join(SALIDAS["datos"], "importancia_variables.csv"), index=False
    )

    log(88, "Ejecutando simulación Monte Carlo (20 000 escenarios)...")
    mc = ejecutar_montecarlo(proy, best, proy["diseno"], n_corridas=20000)
    mc["resumen_df"].to_csv(os.path.join(SALIDAS["datos"], "montecarlo_resumen.csv"), index=False)

    paquete = {
        "modelo": best,
        "nombre": mejor,
        "features": FEATS,
        "targets": TARGETS,
        "metricas": met.to_dict(orient="records"),
        "importancia": imp_df.to_dict(orient="records"),
        "test_sample": {
            "Y_true": np.round(Yte, 4).tolist(),
            "Y_pred": np.round(P_best, 4).tolist(),
        },
        "config": {"n_muestras": n, "capas_mlp": list(capas_mlp), "n_arboles": int(n_arboles), "seed": int(seed)},
    }
    joblib.dump(paquete, os.path.join(SALIDAS["modelo"], "mejor_modelo.joblib"))

    log(94, "Generando figuras 300 dpi...")
    generar_figuras_reporte(proy, paquete, Xte, Yte, P_best, imp, mc)
    log(100, f"Entrenamiento completado. Mejor modelo: {mejor}")
    return paquete


def cargar_paquete_ia():
    ruta = os.path.join(SALIDAS["modelo"], "mejor_modelo.joblib")
    if os.path.exists(ruta):
        return joblib.load(ruta)
    return None


def ejecutar_montecarlo(proy, modelo, diseno, sd_nf=0.50, cov_a=0.12, cov_p=0.10, cov_e=0.15, n_corridas=10000, seed=7):
    """Propaga incertidumbre en Python usando el modelo scikit-learn entrenado."""
    rmc = np.random.default_rng(int(seed))
    nmc = int(n_corridas)
    nf0, a0, p0 = float(diseno["NF"]), float(diseno["a_max"]), float(diseno["P_col"])
    b0, npil0, es0 = float(diseno["B"]), int(round(diseno["n_pil"])), float(diseno["E_s"])

    Xmc = np.column_stack([
        np.clip(rmc.normal(nf0, sd_nf, nmc), 0.5, 4.0),
        np.clip(rmc.lognormal(np.log(max(0.05, a0)), cov_a, nmc), 0.25, 0.55),
        np.clip(rmc.normal(p0, p0 * cov_p, nmc), 60.0, 160.0),
        np.full(nmc, b0),
        np.full(nmc, float(npil0)),
        np.clip(rmc.normal(es0, es0 * cov_e, nmc), 30.0, 80.0),
    ])
    Pmc = modelo.predict(Xmc)
    ev0 = evaluar_vector(proy, nf0, a0, p0, b0, npil0, es0, regimen="sismico")
    w_cab = ev0["aset"]["Wcab"]
    rho_lim = float(proy["normativa"]["rho_lim_mm"])
    qserv_mc = Xmc[:, 2] + w_cab

    ratios = Pmc[:, 0] / qserv_mc
    rhos = Pmc[:, 1]
    pf_q = float(np.mean(Pmc[:, 0] < qserv_mc))
    pf_r = float(np.mean(rhos > rho_lim))

    resumen = pd.DataFrame([
        ["Q_adm_sis_grupo (tnf)", Pmc[:, 0].mean(), Pmc[:, 0].std(),
         np.percentile(Pmc[:, 0], 5), np.percentile(Pmc[:, 0], 95), pf_q],
        ["rho_t (mm)", rhos.mean(), rhos.std(),
         np.percentile(rhos, 5), np.percentile(rhos, 95), pf_r],
    ], columns=["Salida", "Media", "Desv_est", "P5", "P95", "Prob_incumplimiento"]).round(4)

    return {
        "resumen_df": resumen,
        "resumen": resumen.to_dict(orient="records"),
        "ratios": np.round(ratios, 4).tolist(),
        "rhos": np.round(rhos, 4).tolist(),
        "pf_q": pf_q,
        "pf_r": pf_r,
        "p5_q": float(np.percentile(Pmc[:, 0], 5)),
        "p95_rho": float(np.percentile(rhos, 95)),
    }


def generar_figuras_reporte(proy, paquete, Xte=None, Yte=None, P=None, imp=None, mc=None):
    """Genera las 6 figuras en 300 dpi (blanco/negro/grises) para el informe Word."""
    mdl = paquete["modelo"]
    mejor = paquete["nombre"]
    b = dict(proy["diseno"])
    ev_base = evaluar_vector(proy, b["NF"], b["a_max"], b["P_col"], b["B"], b["n_pil"], b["E_s"], "sismico")
    qb, rb = ev_base["resumen"]["Q_adm_sis_grupo"], ev_base["resumen"]["rho_t_mm"]

    if Yte is None:
        Yte = np.array(paquete["test_sample"]["Y_true"])
        P = np.array(paquete["test_sample"]["Y_pred"])

    # 01 Validación
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.4))
    for j, lab in enumerate(["$Q_{adm,sis,grupo}$ (tnf)", r"$\rho_t$ (mm)"]):
        ax = axs[j]
        ax.scatter(Yte[:, j], P[:, j], s=6, c="0.35", edgecolors="none")
        lo, hi = min(Yte[:, j].min(), P[:, j].min()), max(Yte[:, j].max(), P[:, j].max())
        ax.plot([lo, hi], [lo, hi], "k--", lw=0.9, label="Línea 1:1")
        ax.set_xlabel(f"{lab} – modelo físico")
        ax.set_ylabel(f"{lab} – predicho ({mejor})")
        ax.set_title(f"R² = {r2_score(Yte[:, j], P[:, j]):.4f}", fontsize=9)
        ax.legend(loc="upper left", frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(SALIDAS["figuras"], "01_validacion.png"))
    plt.close(fig)

    # 02 Sensibilidad 2D
    def f_mod(nf=b["NF"], am=b["a_max"], pc=b["P_col"], bb=b["B"], npil=b["n_pil"], es=b["E_s"]):
        r = evaluar_vector(proy, nf, am, pc, bb, npil, es, "sismico")["resumen"]
        return r["Q_adm_sis_grupo"], r["rho_t_mm"]

    fig, axs = plt.subplots(2, 2, figsize=(7.2, 5.6))
    for ax, (key, arr, xl, col_txt) in zip(axs.flat[:2], [
        ("nf", np.linspace(0.5, 4.0, 120), "Nivel freático NF (m)", "right"),
        ("am", np.linspace(0.25, 0.55, 120), r"$a_{max}$ (g)", "left"),
    ]):
        y = [f_mod(**{key: x})[0] for x in arr]
        ax.plot(arr, y, "k-", lw=1.2, label="$Q_{adm,sis,grupo}$ (1×2)")
        ax.text(0.98 if col_txt == "right" else 0.02, 0.04,
                f"$Q_{{serv}}$ = {ev_base['resumen']['Qserv']:.1f} tnf (fuera de escala)",
                transform=ax.transAxes, ha=col_txt, va="bottom", fontsize=7, color="0.3")
        bx = b["NF"] if key == "nf" else b["a_max"]
        ax.plot(bx, qb, "o", mfc="white", mec="black", ms=6, label="Caso base")
        ax.set_xlabel(xl); ax.set_ylabel("$Q_{adm,sis,grupo}$ (tnf)")
        ax.legend(frameon=False, fontsize=7, loc="upper right")

    ax = axs[1, 0]
    Bv = np.linspace(0.35, 0.65, 80)
    for npil, lbl, ls in [(1, "1×1 (1 pil.)", ":"), (2, "1×2 (base)", "-"), (4, "2×2 (4 pil.)", "--")]:
        ax.plot(Bv, [f_mod(bb=x, npil=npil)[0] for x in Bv], color="black", ls=ls, lw=1.1, label=lbl)
    ax.axhline(ev_base["resumen"]["Qserv"], color="0.45", ls="-.", lw=0.9, label="$Q_{serv}$ base")
    ax.plot(b["B"], qb, "o", mfc="white", mec="black", ms=6)
    ax.set_xlabel("Lado del pilote B (m)"); ax.set_ylabel("$Q_{adm,sis,grupo}$ (tnf)")
    ax.legend(frameon=False, fontsize=7, loc="upper left")

    ax = axs[1, 1]
    Pv = np.linspace(60, 160, 100)
    for es_v, ls in [(30.0, ":"), (50.0, "-"), (80.0, "--")]:
        ax.plot(Pv, [f_mod(pc=p, es=es_v)[1] for p in Pv], color="black", ls=ls, lw=1.1, label=f"$E_s$ = {es_v:.0f} MPa")
    ax.axhline(25.4, color="0.45", ls="-.", lw=0.9, label="Límite E.050 (25.4 mm)")
    ax.plot(b["P_col"], rb, "o", mfc="white", mec="black", ms=6, label="Caso base")
    ax.set_xlabel("$P_{col}$ (tnf)"); ax.set_ylabel(r"$\rho_t$ (mm)")
    ax.set_ylim(2, 33)
    ax.legend(loc="upper left", fontsize=7.5, frameon=True, ncol=2)
    for a, l in zip(axs.flat, "abcd"):
        a.set_title(f"({l})", loc="left", fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(SALIDAS["figuras"], "02_sensibilidad_2d.png"))
    plt.close(fig)

    # 03 y 04 Superficies 3D
    def surf(fn, xs, ys, xl, yl, zl, nombre, base_pt):
        Xg, Yg = np.meshgrid(xs, ys)
        Zg = np.vectorize(fn)(Xg, Yg)
        fig = plt.figure(figsize=(6.4, 4.8))
        ax = fig.add_subplot(111, projection="3d", computed_zorder=False)
        ax.plot_surface(Xg, Yg, Zg, cmap="Greys", edgecolor="0.3", linewidth=0.25, antialiased=True, alpha=0.9)
        ax.scatter(*base_pt, s=80, c="white", edgecolors="black", linewidths=1.5, zorder=10, depthshade=False)
        ax.set_xlabel(xl, labelpad=8); ax.set_ylabel(yl, labelpad=8); ax.set_zlabel(zl, labelpad=8)
        ax.view_init(elev=25, azim=-130)
        for pane in (ax.xaxis, ax.yaxis, ax.zaxis):
            pane.set_pane_color((1, 1, 1, 1))
        fig.tight_layout()
        fig.savefig(os.path.join(SALIDAS["figuras"], nombre))
        plt.close(fig)

    surf(lambda nf, a: f_mod(nf=nf, am=a)[0], np.linspace(0.5, 4.0, 45), np.linspace(0.25, 0.55, 45),
         "NF (m)", r"$a_{max}$ (g)", "$Q_{adm,sis,grupo}$ (tnf)", "03_superficie_3d_capacidad.png",
         (b["NF"], b["a_max"], qb))
    surf(lambda p, es: f_mod(pc=p, es=es)[1], np.linspace(60, 160, 40), np.linspace(30, 80, 40),
         "$P_{col}$ (tnf)", "$E_s$ (MPa)", r"$\rho_t$ (mm)", "04_superficie_3d_asentamiento.png",
         (b["P_col"], b["E_s"], rb))

    # 05 Importancia
    if imp is not None:
        etq = ["NF", "$a_{max}$", "$P_{col}$", "B", "$n_{pil}$", "$E_s$"]
        fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.1), sharey=True)
        for j, tt in enumerate(["$Q_{adm,sis,grupo}$", r"$\rho_t$"]):
            axs[j].barh(etq, imp[:, j].mean(1), xerr=imp[:, j].std(1), color="0.55",
                        edgecolor="black", lw=0.6, capsize=2)
            axs[j].set_xlabel("Pérdida de R² al permutar")
            axs[j].set_title(tt, fontsize=9)
            if j == 0:
                axs[j].invert_yaxis()
        fig.tight_layout()
        fig.savefig(os.path.join(SALIDAS["figuras"], "05_importancia_variables.png"))
        plt.close(fig)

    # 06 Monte Carlo
    if mc is not None:
        fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
        axs[0].hist(mc["ratios"], bins=50, color="0.65", edgecolor="black", lw=0.3)
        axs[0].axvline(1.0, color="black", ls="--", lw=1, label="$Q_{adm,sis,grupo}$ = $Q_{serv}$")
        axs[0].set_xlabel("$Q_{adm,sis,grupo}$ / $Q_{serv}$"); axs[0].set_ylabel("Frecuencia")
        axs[1].hist(mc["rhos"], bins=50, color="0.65", edgecolor="black", lw=0.3)
        axs[1].axvline(mc["p95_rho"], color="black", ls="--", lw=1, label="Percentil 95")
        axs[1].set_xlabel(r"$\rho_t$ (mm)")
        for a, l in zip(axs, "ab"):
            a.set_ylim(0, max(a.get_ylim()[1] * 1.18, 1550))
            a.legend(loc="upper right", fontsize=7.5, frameon=True)
            a.set_title(f"({l})", loc="left", fontsize=9)
        fig.tight_layout()
        fig.savefig(os.path.join(SALIDAS["figuras"], "06_incertidumbre_montecarlo.png"))
        plt.close(fig)
