"""Asentamiento de grupo (zapata equivalente), individual (Vesic 1977) y curva carga–asentamiento."""
import math


def modulo_confinado(E_s, mu=0.30):
    """Módulo edométrico M [tnf/m2] a partir de E_s [MPa] (1 MPa = 102 tnf/m2)."""
    E_tm2 = E_s * 102.0
    return E_tm2 * (1.0 - mu) / ((1.0 - 2.0 * mu) * (1.0 + mu))


def evaluar_asentamientos(proy, cap_res, P_col, B, L, E_s):
    """Calcula asentamiento de grupo por zapata equivalente y asentamiento individual de Vesic."""
    norm = proy["normativa"]
    volado = float(norm["volado_cab"])
    h_cab = float(norm["h_cab"])
    gamma_c = float(norm["gamma_c"])
    fc = float(norm["fc_kgcm2"])
    mu = float(norm["mu"])

    m, n, n_tot = cap_res["m"], cap_res["n"], cap_res["n_pil"]
    s = 4.0 * B
    BG = (n - 1) * s + B
    LG = (m - 1) * s + B
    Le = BG + 2.0 * volado
    Be = LG + 2.0 * volado
    Wcab = Le * Be * h_cab * gamma_c
    Qserv = P_col + Wcab
    Qw = Qserv / n_tot

    M_mod = modulo_confinado(E_s, mu)
    subcapas = []
    for idx, zf in enumerate((0.5, 1.5, 2.5), start=1):
        dq = Qserv / ((BG + zf) * (LG + zf))
        dr = dq * (1.0 / M_mod) * 1000.0
        subcapas.append({
            "capa": idx, "z_ini": L + idx - 1.0, "z_fin": L + idx,
            "zf": zf, "delta_q": dq, "M": M_mod, "rho_mm": dr,
        })
    rho_grupo = sum(c["rho_mm"] for c in subcapas)

    # Vesic (1977) individual con reparto de Meyerhof estático
    mey = cap_res["meyerhof"]
    Qwp = Qw * (mey["Qp"] / mey["Qu_est"])
    Qwf = Qw * (mey["Qf_est"] / mey["Qu_est"])
    Ep = 15000.0 * math.sqrt(fc) * 10.0  # tnf/m2
    qp_tm2 = cap_res["qp_mey_kgcm2"] * 10.0
    Cp = 0.03
    Cs = (0.93 + 0.16 * math.sqrt(L / B)) * Cp

    rho_ce = (Qw * L / ((B ** 2) * Ep)) * 1000.0
    rho_p = (Qwp * Cp / (B * qp_tm2)) * 1000.0
    rho_s = (Qwf * Cs / (L * qp_tm2)) * 1000.0
    rho_vesic = rho_ce + rho_p + rho_s

    return {
        "s": s, "BG": BG, "LG": LG, "Le": Le, "Be": Be, "Wcab": Wcab,
        "Qserv": Qserv, "Qw": Qw, "E_s": E_s, "M_mod": M_mod,
        "subcapas": subcapas, "rho_grupo_mm": rho_grupo,
        "rho_vesic_mm": rho_vesic, "rho_ce": rho_ce, "rho_p": rho_p, "rho_s": rho_s,
    }


def curva_carga_asentamiento(cap_res, aset_res, n_pts=60):
    """Curva hiperbólica simplificada Q–ρ del grupo (estático vs sísmico)."""
    mey = cap_res["meyerhof"]
    k0 = max(1e-3, aset_res["Qserv"] / max(1e-4, aset_res["rho_grupo_mm"]))

    def gen(Qu_grp):
        q_arr, r_arr = [], []
        for i in range(n_pts + 1):
            q = (Qu_grp * 0.90) * (i / n_pts)
            r = (q / k0) / (1.0 - q / Qu_grp)
            q_arr.append(round(q, 3))
            r_arr.append(round(r, 3))
        return {"Q": q_arr, "rho": r_arr, "Qu_grp": Qu_grp}

    return {"estatico": gen(mey["Qu_est_grp"]), "sismico": gen(mey["Qu_sis_grp"])}
