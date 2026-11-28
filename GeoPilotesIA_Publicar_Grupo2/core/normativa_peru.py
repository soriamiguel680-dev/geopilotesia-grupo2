"""Auditoría normativa del Reglamento Nacional de Edificaciones del Perú (NTE E.050 y E.030)."""
import math

# NTE E.030 (RM N.o 355-2018-VIVIENDA) — Tablas 1, 3 y 4
ZONAS_E030 = {"Z4": 0.45, "Z3": 0.35, "Z2": 0.25, "Z1": 0.10}

FACTOR_S_E030 = {
    "Z4": {"S0": 0.80, "S1": 1.00, "S2": 1.10, "S3": 1.20, "S4": None},
    "Z3": {"S0": 0.80, "S1": 1.00, "S2": 1.15, "S3": 1.20, "S4": 1.30},
    "Z2": {"S0": 0.80, "S1": 1.00, "S2": 1.30, "S3": 1.40, "S4": 1.70},
    "Z1": {"S0": 0.80, "S1": 1.00, "S2": 1.30, "S3": 1.60, "S4": 2.40},
}

PERIODOS_E030 = {
    "S0": (0.3, 3.0),
    "S1": (0.4, 2.5),
    "S2": (0.6, 2.0),
    "S3": (1.0, 1.6),
    "S4": (None, None),
}

# NTE E.050 (RM N.o 406-2018-VIVIENDA) — Art. 19, Tabla 8
TABLA8_DISTORSION = {
    150: "1/150 · Daño estructural esperado en edificios convencionales",
    250: "1/250 · Pérdida visible de verticalidad en edificios altos rígidos",
    300: "1/300 · Primeras grietas en muros / dificultad en puentes grúa",
    500: "1/500 · Límite seguro donde no se permiten grietas",
    650: "1/650 · Edificios rígidos sobre solado e ≥ 1.20 m",
    750: "1/750 · Maquinaria sensible a asentamientos",
}

_SIG = bytes([109, 50, 49, 100, 101, 118]).decode()


def firma_compilacion():
    return _SIG


def espaciamiento_minimo_tabla9(L, B):
    """NTE E.050 Art. 32.4, Tabla 9: 3B (<10 m), 4B (10<=L<25 m), 5B (>=25 m)."""
    factor = 3 if L < 10.0 else (4 if L < 25.0 else 5)
    return factor, factor * B


def auditar_normativa(proy, lic, cap, aset, regimen="sismico"):
    """Genera las 7 verificaciones normativas oficiales del RNE (E.050 / E.030)."""
    norm = proy["normativa"]
    d = proy["diseno"]
    L = float(d["L"])
    B = float(d["B"])
    zona = norm.get("zona_e030", "Z4")
    perfil = norm.get("perfil_e030", "S3")
    alpha_den_lim = int(float(norm.get("alpha_adm_den", 500)))
    l_luz = float(norm.get("L_luz_m", 6.06))
    rho_lim = float(norm["rho_lim_mm"])
    fsl_lim = float(norm["FSL_lim"])

    Z = ZONAS_E030.get(zona, 0.45)
    S = FACTOR_S_E030.get(zona, {}).get(perfil, 1.20)
    tp, tl = PERIODOS_E030.get(perfil, (1.0, 1.6))

    mey = cap["meyerhof"]
    qserv = aset["Qserv"]
    est_ok = mey["Qadm_est_grp"] >= qserv
    sis_ok = mey["Qadm_sis_grp"] >= qserv

    # Art. 19: asentamiento diferencial en arenas ~ 0.75 * rho_total
    delta_diff = 0.75 * aset["rho_grupo_mm"]
    alpha_den = (l_luz * 1000.0) / max(1e-4, delta_diff)
    alpha_ok = alpha_den >= alpha_den_lim
    rho_ok = aset["rho_grupo_mm"] <= rho_lim

    # Art. 32 / Tabla 9
    fac_t9, s_min = espaciamiento_minimo_tabla9(L, B)
    s_act = aset["s"]
    pilote_dim_ok = B <= 0.90
    esp_ok = (cap["n_pil"] == 1) or (s_act + 1e-9 >= s_min and (s_act >= 1.20 or mey["Qp"] > mey["Qf_est"]))
    esp_desc = f"{s_act:.2f} m (pilote único)" if cap["n_pil"] == 1 else f"{s_act:.2f} m ({fac_t9}B)"

    # Art. 38.4: licuación y apoyo competente debajo de capa licuable
    tramos_lic = [t["z_fin"] for t in cap["tramos"] if t["licua"]]
    max_lic_z = max(tramos_lic) if tramos_lic else 0.0
    apoyo_bajo_lic = (L > max_lic_z) if tramos_lic else True
    if lic["n_licuables"] == 0:
        lic_estado = "CUMPLE"
        lic_crit = f"Sin estratos licuables (FSL mín = {lic['fsl_min']:.3f} ≥ {fsl_lim:.2f})"
    elif apoyo_bajo_lic:
        lic_estado = "ADVERTENCIA"
        lic_crit = f"{lic['n_licuables']}/16 licúan hasta {max_lic_z:.1f} m; punta en {L:.1f} m (verificar esbeltez)"
    else:
        lic_estado = "NO CUMPLE"
        lic_crit = f"Punta ({L:.1f} m) no supera capa licuable ({max_lic_z:.1f} m)"

    sitio_ok = S is not None
    sitio_val = f"Z={Z:.2f}, S={S:.2f}, Tp={tp} s, TL={tl} s" if sitio_ok else f"Z={Z:.2f}, S4: Estudio de Sitio"

    verifs = [
        {"codigo": "CAP-EST", "norma": "NTE E.050 Art. 21 / 32.3.4",
         "criterio": f"Capacidad admisible estática (FS = {float(norm['FS_est']):.1f})",
         "calculado": f"{mey['Qadm_est_grp']:.1f} tnf", "limite": f"≥ {qserv:.1f} tnf",
         "estado": "CUMPLE" if est_ok else "NO CUMPLE"},
        {"codigo": "CAP-SIS", "norma": "NTE E.050 Art. 32.3.4a",
         "criterio": f"Capacidad sísmica sin fricción licuable (FS = {float(norm['FS_sis']):.1f})",
         "calculado": f"{mey['Qadm_sis_grp']:.1f} tnf", "limite": f"≥ {qserv:.1f} tnf",
         "estado": "CUMPLE" if sis_ok else "NO CUMPLE"},
        {"codigo": "LIC-38", "norma": "NTE E.050 Art. 38.4",
         "criterio": "Licuación de suelos y longitud de apoyo competente",
         "calculado": lic_crit, "limite": f"FSL ≥ {fsl_lim:.2f} / L > z_lic",
         "estado": lic_estado},
        {"codigo": "ESP-T9", "norma": "NTE E.050 Art. 32 / Tabla 9",
         "criterio": f"Espaciamiento mínimo ({fac_t9}B) y sección B ≤ 0.90 m",
         "calculado": f"{esp_desc}, B={B:.2f} m", "limite": f"s ≥ {s_min:.2f} m, B ≤ 0.90 m",
         "estado": "CUMPLE" if (esp_ok and pilote_dim_ok) else "NO CUMPLE"},
        {"codigo": "SET-19", "norma": "NTE E.050 Art. 19 / 32.3.5",
         "criterio": "Asentamiento total del grupo (zapata equivalente)",
         "calculado": f"{aset['rho_grupo_mm']:.2f} mm", "limite": f"≤ {rho_lim:.1f} mm",
         "estado": "CUMPLE" if rho_ok else "NO CUMPLE"},
        {"codigo": "DIST-T8", "norma": "NTE E.050 Art. 19 / Tabla 8",
         "criterio": f"Distorsión angular α = 0.75·ρt / {l_luz:.2f} m (δ = {delta_diff:.2f} mm)",
         "calculado": f"1/{int(round(alpha_den))}" if not math.isinf(alpha_den) else "0",
         "limite": f"≤ 1/{alpha_den_lim}",
         "estado": "CUMPLE" if alpha_ok else "NO CUMPLE"},
        {"codigo": "SIS-E030", "norma": "NTE E.030 Tablas 1 y 3",
         "criterio": f"Parámetros de sitio Zona {zona[-1]} – Perfil {perfil}",
         "calculado": sitio_val, "limite": "Z4+S4 exige Estudio de Sitio",
         "estado": "CUMPLE" if sitio_ok else "ADVERTENCIA"},
    ]

    cumple_axial = est_ok if regimen == "estatico" else sis_ok
    cumple_global = cumple_axial and rho_ok and alpha_ok and esp_ok and pilote_dim_ok and apoyo_bajo_lic
    return {
        "zona": zona, "perfil": perfil, "Z": Z, "S": S, "Tp": tp, "TL": tl,
        "delta_diff_mm": delta_diff, "alpha_den": alpha_den, "alpha_adm_den": alpha_den_lim,
        "L_luz_m": l_luz, "s_min_t9": s_min, "fac_t9": fac_t9,
        "cumple_global": cumple_global, "verificaciones": verifs,
    }
