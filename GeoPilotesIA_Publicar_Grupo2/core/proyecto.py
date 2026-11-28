"""Gestión, validación estricta e importación/exportación de proyectos geotécnicos."""
import copy
import csv
import json
import math
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PROJECT_PATH = os.path.join(ROOT_DIR, "datos_base", "chimbote_dd1.json")


def _fnum(val, nombre):
    try:
        x = float(val)
    except (TypeError, ValueError):
        raise ValueError(f"'{nombre}' debe ser un número válido.")
    if not math.isfinite(x):
        raise ValueError(f"'{nombre}' no puede ser NaN o infinito.")
    return x


def cargar_proyecto(ruta=None):
    """Carga un archivo .json y valida su estructura."""
    path = ruta or DEFAULT_PROJECT_PATH
    with open(path, "r", encoding="utf-8") as f:
        proy = json.load(f)
    # Compatibilidad con proyectos previos sin campos RNE
    proy.setdefault("normativa", {})
    proy["normativa"].setdefault("zona_e030", "Z4")
    proy["normativa"].setdefault("perfil_e030", "S3")
    proy["normativa"].setdefault("alpha_adm_den", 500)
    proy["normativa"].setdefault("L_luz_m", 6.06)
    validar_proyecto(proy)
    return proy


def guardar_proyecto(proy, ruta):
    """Valida y guarda el proyecto en disco en formato JSON legible."""
    validar_proyecto(proy)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(proy, f, ensure_ascii=False, indent=2)


def clonar_proyecto(proy):
    return copy.deepcopy(proy)


def sincronizar_fuste(proy):
    """Propaga ediciones en SPT o estratos hacia los tramos de fuste."""
    spt_map = {int(r["id"]): r for r in proy["spt"]}
    estratos = proy["estratos"]
    for t in proy["fuste"]:
        sid = int(t["id_spt"])
        if sid in spt_map:
            t["N"] = float(spt_map[sid]["N"])
        zm = 0.5 * (float(t["z_ini"]) + float(t["z_fin"]))
        for e in estratos:
            if float(e["z_ini"]) <= zm <= float(e["z_fin"]):
                t["sucs"] = e["sucs"]
                break
        t["dL"] = round(float(t["z_fin"]) - float(t["z_ini"]), 4)


def validar_proyecto(proy):
    """Verifica coherencia física estricta contra entradas inválidas."""
    for k in ("meta", "normativa", "diseno", "estratos", "spt", "fuste"):
        if k not in proy:
            raise ValueError(f"Falta la sección '{k}' en el proyecto.")
    n, d = proy["normativa"], proy["diseno"]

    fs_e = _fnum(n["FS_est"], "FS estático")
    fs_s = _fnum(n["FS_sis"], "FS sísmico")
    if not (1.5 <= fs_e <= 5.0 and 1.2 <= fs_s <= 5.0):
        raise ValueError("FS estático debe estar en [1.5, 5.0] y FS sísmico en [1.2, 5.0].")

    fsl_lim = _fnum(n["FSL_lim"], "FSL límite")
    if not (1.0 <= fsl_lim <= 2.5):
        raise ValueError("FSL límite debe estar entre 1.0 y 2.5.")

    rho_lim = _fnum(n["rho_lim_mm"], "Asentamiento límite")
    if not (5.0 <= rho_lim <= 100.0):
        raise ValueError("El asentamiento límite debe estar entre 5 y 100 mm.")

    mu = _fnum(n["mu"], "Poisson μ")
    if not (0.05 <= mu <= 0.45):
        raise ValueError("La relación de Poisson μ debe estar en [0.05, 0.45] (evita singularidad en 0.50).")

    ce = _fnum(n["CE"], "CE")
    cn_max = _fnum(n["CN_max"], "CN máx")
    if not (0.3 <= ce <= 1.2 and 1.0 <= cn_max <= 2.5):
        raise ValueError("CE debe estar en [0.3, 1.2] y CN máx en [1.0, 2.5].")

    fc_c = _fnum(n["fc_kgcm2"], "f'c")
    l_luz = _fnum(n.get("L_luz_m", 6.06), "Luz entre columnas")
    if fc_c < 140.0 or l_luz < 1.5:
        raise ValueError("f'c debe ser ≥ 140 kgf/cm² y la luz entre columnas ≥ 1.5 m.")

    if not proy["estratos"] or not proy["spt"]:
        raise ValueError("El perfil y el sondeo SPT no pueden estar vacíos.")

    prev_zf = None
    for i, e in enumerate(proy["estratos"], start=1):
        zi = _fnum(e["z_ini"], f"Estrato {i} z_ini")
        zf = _fnum(e["z_fin"], f"Estrato {i} z_fin")
        gn = _fnum(e["g_nat"], f"Estrato {i} γ_nat")
        gs = _fnum(e["g_sat"], f"Estrato {i} γ_sat")
        fc = _fnum(e["fc"], f"Estrato {i} FC")
        if zf <= zi:
            raise ValueError(f"Estrato {i}: z_fin ({zf}) debe ser mayor que z_ini ({zi}).")
        if prev_zf is not None and abs(zi - prev_zf) > 1e-6:
            raise ValueError(f"Estrato {i}: z_ini ({zi}) debe continuar exactamente desde {prev_zf}.")
        prev_zf = zf
        if not (0.5 <= gn <= gs <= 2.8) or not (0.0 <= fc <= 100.0):
            raise ValueError(f"Estrato {i}: pesos específicos (0.5 ≤ γ_nat ≤ γ_sat ≤ 2.8) o FC [0–100 %] inválidos.")

    for i, s in enumerate(proy["spt"], start=1):
        z = _fnum(s["z"], f"SPT {i} z")
        nv = _fnum(s["N"], f"SPT {i} N")
        fc = _fnum(s["fc"], f"SPT {i} FC")
        if z <= 0.0 or z > prev_zf or not (1.0 <= nv <= 120.0) or not (0.0 <= fc <= 100.0):
            raise ValueError(f"SPT #{i}: valores fuera de rango (z ∈ (0, {prev_zf}], N ∈ [1, 120], FC ∈ [0, 100]).")

    B = _fnum(d["B"], "Lado B")
    L = _fnum(d["L"], "Longitud L")
    if not (0.25 <= B <= 0.90):
        raise ValueError("El lado del pilote B debe estar entre 0.25 y 0.90 m (Art. 32 E.050).")
    if not (4.0 <= L <= prev_zf):
        raise ValueError(f"La longitud del pilote L debe estar entre 4.0 m y la profundidad del sondeo ({prev_zf:.1f} m).")

    sincronizar_fuste(proy)


def importar_spt_csv(proy, ruta_csv):
    """Importa ensayos SPT desde CSV (columnas: id, z, N, fc) y actualiza el proyecto."""
    nuevos = []
    with open(ruta_csv, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            norm = {k.strip().lower(): v for k, v in row.items() if k}
            z = float(norm.get("z") or norm.get("prof") or norm.get("profundidad"))
            n_val = float(norm.get("n") or norm.get("nspt") or norm.get("n_campo"))
            fc = float(norm.get("fc") or norm.get("fc_pct") or norm.get("finos") or 15.0)
            sid = int(float(norm.get("id") or idx))
            nuevos.append({"id": sid, "z": z, "N": n_val, "fc": fc})
    if len(nuevos) < 3:
        raise ValueError("El CSV debe contener al menos 3 ensayos SPT válidos.")
    nuevos.sort(key=lambda r: r["z"])
    out = clonar_proyecto(proy)
    out["spt"] = nuevos
    for t in out["fuste"]:
        zm = 0.5 * (float(t["z_ini"]) + float(t["z_fin"]))
        nearest = min(nuevos, key=lambda r: abs(r["z"] - zm))
        t["id_spt"] = nearest["id"]
    validar_proyecto(out)
    return out
