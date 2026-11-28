"""Capacidad de carga individual (Meyerhof, Aoki–Velloso, Décourt–Quaresma) y de grupo (Converse–Labarre)."""
import math

GRUPO_CFG = {1: (1, 1), 2: (1, 2), 3: (1, 3), 4: (2, 2)}
AOKI_PARAM = {"SM": (8.0, 0.020), "SP": (10.0, 0.014)}


def eficiencia_grupo(n_pil, B):
    """Eficiencia de Converse–Labarre para grupo (m × n) con espaciamiento s = 4B."""
    n_int = int(round(n_pil))
    m, n = GRUPO_CFG.get(n_int, (1, 2))
    if m * n == 1:
        return 1.0, m, n
    theta = math.degrees(math.atan(B / (4.0 * B)))
    eta = 1.0 - theta * ((n - 1) * m + (m - 1) * n) / (90.0 * m * n)
    return eta, m, n


def _np_punta(proy, L):
    """Calcula Np de Meyerhof/Aoki y Np de Décourt (tope 50) con los 2 ensayos cercanos a la punta."""
    cercanos = sorted(proy["spt"], key=lambda r: abs(float(r["z"]) - L))[:2]
    vals = [float(r["N"]) for r in cercanos]
    np_mey = sum(vals) / len(vals)
    np_dec = sum(min(v, 50.0) for v in vals) / len(vals)
    return np_mey, np_dec


def evaluar_capacidad(proy, lic_res, B, L, n_pil):
    """Calcula los tres métodos empíricos, eficiencia de grupo y perfil de carga axial Q(z)."""
    norm = proy["normativa"]
    fs_est = float(norm["FS_est"])
    fs_sis = float(norm["FS_sis"])
    lic_map = lic_res["lic_map"]

    np_mey, np_dec = _np_punta(proy, L)
    qp_mey = min(0.4 * np_mey * (L / B), 4.0 * np_mey)  # kgf/cm2
    Qp_mey = qp_mey * 10.0 * (B ** 2)                  # tnf
    Qp_aoki = (8.0 * np_mey / 1.75) * 10.0 * (B ** 2)
    Qp_dec = 40.0 * np_dec * (B ** 2)

    tramos = []
    for t in proy["fuste"]:
        z0, z1 = float(t["z_ini"]), float(t["z_fin"])
        if z0 >= L:
            break
        z1_eff = min(z1, L)
        dL = z1_eff - z0
        N = float(t["N"])
        sid = int(t["id_spt"])
        sucs = t["sucs"]
        As = 4.0 * B * dL
        licua = lic_map.get(sid, (9.9, False))[1]

        qf_m = (N / 5.0) * As
        K_a, al_a = AOKI_PARAM.get(sucs, (8.0, 0.020))
        qf_a = (al_a * K_a * N / 3.50) * 10.0 * As
        qf_d = (N / 3.0 + 1.0) * As

        tramos.append({
            "z_ini": z0, "z_fin": z1_eff, "dL": dL, "sucs": sucs, "N": N,
            "id_spt": sid, "As": As, "licua": licua,
            "Qf_mey_est": qf_m, "Qf_mey_sis": 0.0 if licua else qf_m,
            "Qf_aoki_est": qf_a, "Qf_aoki_sis": 0.0 if licua else qf_a,
            "Qf_dec_est": qf_d, "Qf_dec_sis": 0.0 if licua else qf_d,
        })

    eta, m, n = eficiencia_grupo(n_pil, B)
    n_tot = m * n

    def resumir(nombre, Qp, k_est, k_sis):
        qf_e = sum(x[k_est] for x in tramos)
        qf_s = sum(x[k_sis] for x in tramos)
        qu_e, qu_s = Qp + qf_e, Qp + qf_s
        qa_e, qa_s = qu_e / fs_est, qu_s / fs_sis
        return {
            "metodo": nombre, "Qp": Qp, "Qf_est": qf_e, "Qf_sis": qf_s,
            "Qu_est": qu_e, "Qu_sis": qu_s,
            "Qadm_est_ind": qa_e, "Qadm_sis_ind": qa_s,
            "Qadm_est_grp": n_tot * eta * qa_e, "Qadm_sis_grp": n_tot * eta * qa_s,
            "Qu_est_grp": n_tot * eta * qu_e, "Qu_sis_grp": n_tot * eta * qu_s,
        }

    metodos = [
        resumir("Meyerhof (1976)", Qp_mey, "Qf_mey_est", "Qf_mey_sis"),
        resumir("Aoki y Velloso (1975)", Qp_aoki, "Qf_aoki_est", "Qf_aoki_sis"),
        resumir("Décourt y Quaresma (1978)", Qp_dec, "Qf_dec_est", "Qf_dec_sis"),
    ]

    return {
        "np_mey": np_mey, "np_dec": np_dec, "qp_mey_kgcm2": qp_mey,
        "eta": eta, "m": m, "n": n, "n_pil": n_tot,
        "metodos": metodos, "meyerhof": metodos[0], "tramos": tramos,
    }


def perfil_carga_axial(tramos, meyerhof, Qw):
    """Construye perfiles Q(z) bajo carga de trabajo Qw (estático vs sísmico)."""
    qu_e, qu_s = meyerhof["Qu_est"], meyerhof["Qu_sis"]
    qe, qs = Qw, Qw
    pts_est = [{"z": 0.0, "Q": qe}]
    pts_sis = [{"z": 0.0, "Q": qs, "licua": False}]
    for t in tramos:
        qe = max(0.0, qe - Qw * (t["Qf_mey_est"] / qu_e))
        qs = max(0.0, qs - Qw * (t["Qf_mey_sis"] / qu_s))
        pts_est.append({"z": t["z_fin"], "Q": qe})
        pts_sis.append({"z": t["z_fin"], "Q": qs, "licua": t["licua"]})
    return {"estatico": pts_est, "sismico": pts_sis}
