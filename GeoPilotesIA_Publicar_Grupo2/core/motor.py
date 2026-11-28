"""Orquestador de cálculo geotécnico completo + auditoría normativa RNE."""
from .licuefaccion import evaluar_licuefaccion
from .capacidad import evaluar_capacidad, perfil_carga_axial
from .asentamientos import evaluar_asentamientos, curva_carga_asentamiento
from .normativa_peru import auditar_normativa


def evaluar_vector(proy, NF, a_max, P_col, B, n_pil, E_s, regimen="sismico"):
    """Evalúa un escenario dado a partir de las 6 variables críticas sobre el proyecto activo."""
    L = float(proy["diseno"]["L"])
    lic = evaluar_licuefaccion(proy, float(NF), float(a_max), regimen=regimen)
    cap = evaluar_capacidad(proy, lic, float(B), L, int(round(n_pil)))
    aset = evaluar_asentamientos(proy, cap, float(P_col), float(B), L, float(E_s))
    mey = cap["meyerhof"]

    proy_eval = {**proy, "diseno": {**proy["diseno"], "NF": float(NF), "a_max": float(a_max),
                                    "P_col": float(P_col), "B": float(B),
                                    "n_pil": int(round(n_pil)), "E_s": float(E_s)}}
    audit = auditar_normativa(proy_eval, lic, cap, aset, regimen=regimen)

    q_activo_grp = mey["Qadm_est_grp"] if regimen == "estatico" else mey["Qadm_sis_grp"]
    q_activo_ind = mey["Qadm_est_ind"] if regimen == "estatico" else mey["Qadm_sis_ind"]
    rho_lim = float(proy["normativa"]["rho_lim_mm"])
    margen = q_activo_grp / aset["Qserv"]
    cumple = audit["cumple_global"]

    return {
        "inputs": {"NF": float(NF), "a_max": float(a_max), "P_col": float(P_col),
                   "B": float(B), "n_pil": int(round(n_pil)), "E_s": float(E_s),
                   "L": L, "regimen": regimen},
        "lic": lic,
        "cap": cap,
        "aset": aset,
        "normativa_audit": audit,
        "q_axial": perfil_carga_axial(cap["tramos"], mey, aset["Qw"]),
        "q_rho": curva_carga_asentamiento(cap, aset),
        "resumen": {
            "fsl_min": lic["fsl_min"],
            "n_licuables": lic["n_licuables"],
            "eta": cap["eta"],
            "Q_adm_est_ind": mey["Qadm_est_ind"],
            "Q_adm_sis_ind": mey["Qadm_sis_ind"],
            "Q_adm_est_grupo": mey["Qadm_est_grp"],
            "Q_adm_sis_grupo": mey["Qadm_sis_grp"],
            "Q_adm_activo_ind": q_activo_ind,
            "Q_adm_activo_grupo": q_activo_grp,
            "Qf_perdida": mey["Qf_est"] - mey["Qf_sis"],
            "Qserv": aset["Qserv"],
            "Qw": aset["Qw"],
            "rho_t_mm": aset["rho_grupo_mm"],
            "rho_vesic_mm": aset["rho_vesic_mm"],
            "margen_axial": margen,
            "cumple": cumple,
            "rho_lim_mm": rho_lim,
            "alpha_den": audit["alpha_den"],
            "alpha_adm_den": audit["alpha_adm_den"],
            "factor_S": audit["S"],
        },
    }


def evaluar_proyecto(proy, regimen="sismico"):
    """Evalúa usando los valores actuales en proy['diseno']."""
    d = proy["diseno"]
    return evaluar_vector(proy, d["NF"], d["a_max"], d["P_col"], d["B"], d["n_pil"], d["E_s"], regimen=regimen)
