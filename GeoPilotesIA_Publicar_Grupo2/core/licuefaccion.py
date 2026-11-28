"""Evaluación de esfuerzos verticales y potencial de licuefacción (Seed–Idriss / Youd et al., 2001)."""
import math


def sigma_v(estratos, z, NF):
    """Esfuerzo vertical total [kgf/cm2] integrando peso específico natural y saturado."""
    s = 0.0
    for e in estratos:
        zi, zf = float(e["z_ini"]), float(e["z_fin"])
        if z <= zi:
            break
        top, bot = zi, min(zf, z)
        dry = max(0.0, min(bot, NF) - top)
        wet = (bot - top) - dry
        s += float(e["g_nat"]) * dry + float(e["g_sat"]) * wet
    return s / 10.0


def factor_CR(Lv):
    """Factor de corrección por longitud de varillas según Youd et al. (2001)."""
    if Lv < 3.0:
        return 0.75
    if Lv < 4.0:
        return 0.80
    if Lv < 6.0:
        return 0.85
    if Lv < 10.0:
        return 0.95
    return 1.00


def evaluar_licuefaccion(proy, NF, a_max, regimen="sismico"):
    """Evalúa los 16 ensayos SPT bajo el nivel freático y aceleración sísmica dados."""
    norm = proy["normativa"]
    estratos = proy["estratos"]
    ce = float(norm["CE"])
    cb = float(norm["CB"])
    cs = float(norm["CS"])
    cn_max = float(norm["CN_max"])
    fsl_lim = float(norm["FSL_lim"])
    es_sismico = (regimen != "estatico")

    filas = []
    lic_map = {}
    for s in proy["spt"]:
        sid = int(s["id"])
        z = float(s["z"])
        N = float(s["N"])
        FC = float(s["fc"])

        n60 = N * ce * cb * cs * factor_CR(z + 2.0)
        sv = sigma_v(estratos, z, NF)
        u = max(0.0, z - NF) * 0.1
        sve = max(1e-4, sv - u)
        cn = min((1.0 / sve) ** 0.5, cn_max)
        n160 = n60 * cn

        if FC <= 5.0:
            a, b = 0.0, 1.0
        elif FC < 35.0:
            a = math.exp(1.76 - 190.0 / (FC ** 2))
            b = 0.99 + (FC ** 1.5) / 1000.0
        else:
            a, b = 5.0, 1.2
        ncs = a + b * n160

        if ncs < 30.0:
            crr = 1.0 / (34.0 - ncs) + ncs / 135.0 + 50.0 / ((10.0 * ncs + 45.0) ** 2) + 1.0 / 200.0
        else:
            crr = 0.600

        rd = 1.0 - 0.00765 * z if z <= 9.2 else 1.174 - 0.0267 * z
        csr = 0.65 * a_max * (sv / sve) * rd
        fsl = crr / max(1e-6, csr)

        bajo_nf = z > NF
        licua = es_sismico and bajo_nf and (fsl < fsl_lim)
        estado = "Licuable" if licua else ("Estable" if bajo_nf else "Sobre NF")
        if not es_sismico and bajo_nf and fsl < fsl_lim:
            estado = "Estable (sin sismo)"

        lic_map[sid] = (fsl, licua)
        filas.append({
            "id": sid, "z": z, "N": N, "fc": FC, "N60": n60,
            "sigma_v": sv, "u": u, "sigma_vp": sve, "CN": cn, "N160": n160,
            "Ncs": ncs, "CSR": csr, "CRR75": crr, "FSL": fsl,
            "bajo_nf": bajo_nf, "licua": licua, "estado": estado,
        })

    fsl_eval = [r["FSL"] for r in filas if r["bajo_nf"]]
    fsl_min = min(fsl_eval) if fsl_eval else float("nan")
    n_lic = sum(1 for r in filas if r["licua"])
    return {"spt": filas, "lic_map": lic_map, "fsl_min": fsl_min, "n_licuables": n_lic}
