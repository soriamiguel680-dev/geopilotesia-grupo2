"""Puente Python <-> UI (PyWebView js_api, RLock concurrente, validación estricta y estado IA)."""
import csv
import math
import os
import threading
from datetime import datetime
import numpy as np

from core.proyecto import (
    cargar_proyecto, guardar_proyecto, clonar_proyecto,
    validar_proyecto, importar_spt_csv,
)
from core.motor import evaluar_vector
from core.normativa_peru import firma_compilacion
from ia.entrenador import (
    RANGOS, cargar_paquete_ia, entrenar_todo,
    ejecutar_montecarlo as mc_python, generar_figuras_reporte,
)

_CLAVES_IA_SENSIBLES = {"FS_sis", "FSL_lim", "CE", "CB", "CS", "CN_max", "volado_cab", "h_cab", "gamma_c", "mu"}


class GeoApi:
    """API thread-safe expuesta a PyWebView y --web con 100 % de cálculo en Python."""

    def __init__(self):
        self._window = None
        self._proy = cargar_proyecto()
        self._archivo_actual = "chimbote_dd1.json"
        self._regimen = "sismico"
        self._paquete_ia = cargar_paquete_ia()
        self._ia_obsoleta = False
        self._logs = []
        self._train_state = {
            "running": False, "pct": 0,
            "msg": "Modelo listo" if self._paquete_ia else "Sin modelo entrenado",
            "error": None,
        }
        self._lock = threading.RLock()
        self._log("Motor Python inicializado (RNE NTE E.050 / E.030 + Chimbote DD1).")

    def set_window(self, win):
        self._window = win

    def _log(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self._logs.append(f"[{ts}] {msg}")
        if len(self._logs) > 80:
            self._logs = self._logs[-80:]

    def _predecir_ia(self, NF, a_max, P_col, B, n_pil, E_s):
        if self._paquete_ia is None:
            return None
        x = np.array([[float(NF), float(a_max), float(P_col), float(B), float(n_pil), float(E_s)]])
        pred = self._paquete_ia["modelo"].predict(x)[0]
        return {"Q_adm_sis_grupo": float(pred[0]), "rho_t_mm": float(pred[1]), "modelo": self._paquete_ia["nombre"]}

    def _resumen_ia(self):
        if not self._paquete_ia:
            return None
        return {
            "nombre": self._paquete_ia["nombre"],
            "metricas": self._paquete_ia["metricas"],
            "importancia": self._paquete_ia["importancia"],
            "test_sample": self._paquete_ia["test_sample"],
            "config": self._paquete_ia.get("config", {}),
        }

    def meta_build(self):
        """Información interna de compilación."""
        return {"id": firma_compilacion()}

    def get_estado_inicial(self):
        with self._lock:
            d = self._proy["diseno"]
            ev = evaluar_vector(self._proy, d["NF"], d["a_max"], d["P_col"], d["B"], d["n_pil"], d["E_s"], self._regimen)
            ia_pred = self._predecir_ia(d["NF"], d["a_max"], d["P_col"], d["B"], d["n_pil"], d["E_s"])
            return {
                "proyecto": clonar_proyecto(self._proy),
                "archivo": self._archivo_actual,
                "regimen": self._regimen,
                "eval": ev,
                "ia_pred": ia_pred,
                "ia_info": self._resumen_ia(),
                "ia_obsoleta": self._ia_obsoleta,
                "train_state": dict(self._train_state),
                "logs": list(self._logs),
            }

    def evaluar(self, NF, a_max, P_col, B, n_pil, E_s, regimen=None):
        with self._lock:
            try:
                nf = max(0.2, min(15.0, float(NF)))
                am = max(0.05, min(1.0, float(a_max)))
                pc = max(10.0, min(500.0, float(P_col)))
                b_val = max(0.25, min(0.90, float(B)))
                npil = max(1, min(4, int(round(float(n_pil)))))
                es = max(10.0, min(250.0, float(E_s)))
                if not all(math.isfinite(v) for v in (nf, am, pc, b_val, es)):
                    return {"ok": False, "error": "Parámetro numérico inválido."}
                if regimen in ("estatico", "sismico"):
                    self._regimen = regimen
                self._proy["diseno"].update({"NF": nf, "a_max": am, "P_col": pc, "B": b_val, "n_pil": npil, "E_s": es})
                ev = evaluar_vector(self._proy, nf, am, pc, b_val, npil, es, self._regimen)
                ia_pred = self._predecir_ia(nf, am, pc, b_val, npil, es)
                return {"ok": True, "eval": ev, "ia_pred": ia_pred, "ia_obsoleta": self._ia_obsoleta,
                        "regimen": self._regimen, "logs": list(self._logs)}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    def simular_onda_sismica(self, pasos=18):
        with self._lock:
            d = self._proy["diseno"]
            a_obj = float(d["a_max"])
            n_pasos = max(4, min(40, int(pasos)))
            seq = []
            for i in range(n_pasos):
                frac = i / max(1, n_pasos - 1)
                a_eff = 0.04 + (a_obj - 0.04) * frac
                ev = evaluar_vector(self._proy, d["NF"], a_eff, d["P_col"], d["B"], d["n_pil"], d["E_s"], "sismico")
                seq.append({"frac": frac, "a_eff": a_eff, "eval": ev})
            return seq

    def actualizar_proyecto(self, datos):
        with self._lock:
            try:
                nuevo = clonar_proyecto(self._proy)
                cambio_ia = ("estratos" in datos or "spt" in datos)
                if "normativa" in datos:
                    for k, v in datos["normativa"].items():
                        if k in _CLAVES_IA_SENSIBLES and nuevo["normativa"].get(k) != v:
                            cambio_ia = True
                if "diseno" in datos and float(datos["diseno"].get("L", nuevo["diseno"]["L"])) != float(nuevo["diseno"]["L"]):
                    cambio_ia = True

                for seccion in ("meta", "normativa", "diseno", "estratos", "spt"):
                    if seccion in datos:
                        if isinstance(datos[seccion], dict):
                            nuevo[seccion].update(datos[seccion])
                        else:
                            nuevo[seccion] = datos[seccion]
                validar_proyecto(nuevo)
                self._proy = nuevo
                if cambio_ia:
                    self._ia_obsoleta = True
                self._log("Proyecto y auditoría RNE actualizados en Python.")
                return {"ok": True, **self.get_estado_inicial()}
            except Exception as exc:
                self._log(f"Validación rechazada: {exc}")
                return {"ok": False, "error": str(exc), "logs": list(self._logs)}

    def restablecer_proyecto(self):
        with self._lock:
            self._proy = cargar_proyecto()
            self._archivo_actual = "chimbote_dd1.json"
            self._regimen = "sismico"
            self._ia_obsoleta = False
            self._log("Proyecto restablecido al caso base Chimbote DD1.")
            return {"ok": True, **self.get_estado_inicial()}

    def abrir_archivo(self):
        if not self._window:
            return {"ok": False, "error": "Diálogo nativo disponible solo en ventana de escritorio."}
        import webview
        rutas = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Proyecto Geotécnico (*.json)",))
        if not rutas:
            return {"ok": False, "cancelado": True}
        with self._lock:
            try:
                self._proy = cargar_proyecto(rutas[0])
                self._archivo_actual = os.path.basename(rutas[0])
                self._ia_obsoleta = True
                self._log(f"Proyecto abierto: {self._archivo_actual}")
                return {"ok": True, **self.get_estado_inicial()}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    def guardar_archivo(self):
        if not self._window:
            return {"ok": False, "error": "Diálogo nativo disponible solo en ventana de escritorio."}
        import webview
        ruta = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename="proyecto_pilotes.json",
                                               file_types=("Proyecto Geotécnico (*.json)",))
        if not ruta:
            return {"ok": False, "cancelado": True}
        with self._lock:
            target = ruta[0] if isinstance(ruta, (list, tuple)) else ruta
            guardar_proyecto(self._proy, target)
            self._archivo_actual = os.path.basename(target)
            self._log(f"Proyecto guardado en {target}")
            return {"ok": True, "archivo": self._archivo_actual, "logs": list(self._logs)}

    def importar_spt(self):
        if not self._window:
            return {"ok": False, "error": "Diálogo nativo disponible solo en ventana de escritorio."}
        import webview
        rutas = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Archivo CSV SPT (*.csv)",))
        if not rutas:
            return {"ok": False, "cancelado": True}
        with self._lock:
            try:
                self._proy = importar_spt_csv(self._proy, rutas[0])
                self._ia_obsoleta = True
                self._log(f"Sondeo SPT importado desde {os.path.basename(rutas[0])}")
                return {"ok": True, **self.get_estado_inicial()}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    def sensibilidad_2d(self, var, out_idx=0):
        with self._lock:
            if var not in RANGOS:
                return {"ok": False, "error": f"Variable desconocida: {var}"}
            d = dict(self._proy["diseno"])
            proy_snap = clonar_proyecto(self._proy)
            mdl = self._paquete_ia["modelo"] if self._paquete_ia else None

        lo, hi = RANGOS[var]
        xs = [1, 2, 3, 4] if var == "n_pil" else np.linspace(lo, hi, 75).tolist()
        y_fis, X_mat = [], []
        for v in xs:
            p = dict(d)
            p[var] = v
            ev = evaluar_vector(proy_snap, p["NF"], p["a_max"], p["P_col"], p["B"], p["n_pil"], p["E_s"], "sismico")
            y_fis.append(ev["resumen"]["Q_adm_sis_grupo"] if int(out_idx) == 0 else ev["resumen"]["rho_t_mm"])
            X_mat.append([p["NF"], p["a_max"], p["P_col"], p["B"], p["n_pil"], p["E_s"]])
        y_ia = mdl.predict(np.array(X_mat))[:, int(out_idx)].tolist() if mdl else []
        return {"ok": True, "xs": xs, "y_fis": y_fis, "y_ia": y_ia, "val_actual": float(d[var]),
                "rho_lim": float(proy_snap["normativa"]["rho_lim_mm"])}

    def superficies_3d(self, mode_rho="E_s"):
        with self._lock:
            d = dict(self._proy["diseno"])
            proy_snap = clonar_proyecto(self._proy)
            mdl = self._paquete_ia["modelo"] if self._paquete_ia else None

        N = 26
        nf_a = np.linspace(0.5, 4.0, N)
        am_a = np.linspace(0.25, 0.55, N)
        NFg, AMg = np.meshgrid(nf_a, am_a)
        Xq = np.column_stack([NFg.ravel(), AMg.ravel(),
                              np.full(NFg.size, d["P_col"]), np.full(NFg.size, d["B"]),
                              np.full(NFg.size, d["n_pil"]), np.full(NFg.size, d["E_s"])])
        zq = (mdl.predict(Xq)[:, 0] if mdl else np.array([evaluar_vector(proy_snap, *r)["resumen"]["Q_adm_sis_grupo"] for r in Xq])).reshape(NFg.shape).tolist()

        p_a = np.linspace(60.0, 160.0, N)
        y_a = np.linspace(30.0, 80.0, N) if mode_rho == "E_s" else np.linspace(0.35, 0.65, N)
        Pg, Yg = np.meshgrid(p_a, y_a)
        Xr = np.column_stack([
            np.full(Pg.size, d["NF"]), np.full(Pg.size, d["a_max"]), Pg.ravel(),
            Yg.ravel() if mode_rho == "B" else np.full(Pg.size, d["B"]),
            np.full(Pg.size, d["n_pil"]),
            Yg.ravel() if mode_rho == "E_s" else np.full(Pg.size, d["E_s"]),
        ])
        zr = (mdl.predict(Xr)[:, 1] if mdl else np.array([evaluar_vector(proy_snap, *r)["resumen"]["rho_t_mm"] for r in Xr])).reshape(Pg.shape).tolist()

        ev0 = evaluar_vector(proy_snap, d["NF"], d["a_max"], d["P_col"], d["B"], d["n_pil"], d["E_s"], "sismico")["resumen"]
        if mdl:
            p0 = mdl.predict(np.array([[d["NF"], d["a_max"], d["P_col"], d["B"], d["n_pil"], d["E_s"]]]))[0]
            pt_q, pt_r = float(p0[0]), float(p0[1])
        else:
            pt_q, pt_r = ev0["Q_adm_sis_grupo"], ev0["rho_t_mm"]
        return {
            "ok": True,
            "q": {"x": nf_a.tolist(), "y": am_a.tolist(), "z": zq, "pt": [d["NF"], d["a_max"], pt_q]},
            "r": {"x": p_a.tolist(), "y": y_a.tolist(), "z": zr, "y_title": "Es (MPa)" if mode_rho == "E_s" else "B (m)",
                  "pt": [d["P_col"], d[mode_rho], pt_r]},
        }

    def iniciar_entrenamiento(self, n_muestras=3000, capas_str="64,64", n_arboles=400, seed=42):
        with self._lock:
            if self._train_state["running"]:
                return {"ok": False, "error": "Ya hay un entrenamiento en curso."}
            try:
                nm = int(float(n_muestras))
                na = int(float(n_arboles))
                sd = int(float(seed))
                capas = tuple(int(x.strip()) for x in str(capas_str).split(",") if x.strip())
                if not (300 <= nm <= 6000) or not (50 <= na <= 600) or not capas:
                    return {"ok": False, "error": "Rangos permitidos: N ∈ [300, 6000], árboles ∈ [50, 600]."}
            except (TypeError, ValueError):
                return {"ok": False, "error": "Parámetros de entrenamiento inválidos."}
            self._train_state = {"running": True, "pct": 2, "msg": "Iniciando entrenamiento en Python...", "error": None}
            proy_snap = clonar_proyecto(self._proy)

        def cb(pct, msg):
            with self._lock:
                self._train_state["pct"] = pct
                self._train_state["msg"] = msg
                self._log(msg)

        def worker():
            try:
                paq = entrenar_todo(proy_snap, n_muestras=nm, capas_mlp=capas, n_arboles=na, seed=sd, cb=cb)
                with self._lock:
                    self._paquete_ia = paq
                    self._ia_obsoleta = False
                    self._train_state = {"running": False, "pct": 100, "msg": f"Listo ({paq['nombre']})", "error": None}
            except Exception as exc:
                with self._lock:
                    self._train_state = {"running": False, "pct": 0, "msg": "Error en entrenamiento", "error": str(exc)}
                    self._log(f"Error entrenando IA: {exc}")

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True}

    def estado_entrenamiento(self):
        with self._lock:
            return {
                "train_state": dict(self._train_state),
                "ia_info": self._resumen_ia() if not self._train_state["running"] else None,
                "ia_obsoleta": self._ia_obsoleta,
                "logs": list(self._logs),
            }

    def ejecutar_montecarlo(self, sd_nf=0.50, cov_a=0.12, cov_p=0.10, cov_e=0.15, n_corridas=10000):
        with self._lock:
            if not self._paquete_ia:
                return {"ok": False, "error": "Entrena el modelo IA primero."}
            proy_snap = clonar_proyecto(self._proy)
            mdl = self._paquete_ia["modelo"]
            dis_snap = dict(self._proy["diseno"])
        try:
            sd = float(sd_nf); ca = float(cov_a); cp = float(cov_p); ce = float(cov_e)
            nmc = int(float(n_corridas))
            if not (0.02 <= sd <= 2.0 and 0.01 <= ca <= 0.50 and 0.01 <= cp <= 0.50 and 0.01 <= ce <= 0.50 and 500 <= nmc <= 25000):
                return {"ok": False, "error": "Parámetros Monte Carlo fuera de rango."}
        except (TypeError, ValueError):
            return {"ok": False, "error": "Parámetros Monte Carlo inválidos."}

        mc = mc_python(proy_snap, mdl, dis_snap, sd_nf=sd, cov_a=ca, cov_p=cp, cov_e=ce, n_corridas=nmc)
        mc.pop("resumen_df", None)
        with self._lock:
            self._log(f"Monte Carlo ejecutado en Python ({nmc} corridas): P5_Q={mc['p5_q']:.1f} tnf, P95_ρt={mc['p95_rho']:.2f} mm.")
            logs = list(self._logs)
        return {"ok": True, **mc, "logs": logs}

    def exportar_figuras(self):
        with self._lock:
            if not self._paquete_ia:
                return {"ok": False, "error": "Entrena el modelo IA primero."}
            proy_snap = clonar_proyecto(self._proy)
            paq = self._paquete_ia
        generar_figuras_reporte(proy_snap, paq)
        with self._lock:
            self._log("Figuras 300 dpi actualizadas en salidas/figuras/.")
            return {"ok": True, "ruta": "salidas/figuras/", "logs": list(self._logs)}

    def exportar_csv_escenario(self):
        with self._lock:
            d = dict(self._proy["diseno"])
            ev = evaluar_vector(self._proy, d["NF"], d["a_max"], d["P_col"], d["B"], d["n_pil"], d["E_s"], self._regimen)
            ia_pred = self._predecir_ia(d["NF"], d["a_max"], d["P_col"], d["B"], d["n_pil"], d["E_s"])
            reg = self._regimen
        r = ev["resumen"]
        fila = {
            "NF_m": d["NF"], "a_max_g": d["a_max"], "P_col_tnf": d["P_col"], "B_m": d["B"],
            "n_pil": d["n_pil"], "E_s_MPa": d["E_s"], "regimen": reg,
            "eta": round(r["eta"], 4),
            "Q_adm_activo_grupo_tnf": round(r["Q_adm_activo_grupo"], 2),
            "Q_adm_sis_IA_tnf": round(ia_pred["Q_adm_sis_grupo"], 2) if ia_pred else "",
            "rho_t_mm": round(r["rho_t_mm"], 2),
            "rho_t_IA_mm": round(ia_pred["rho_t_mm"], 2) if ia_pred else "",
            "rho_vesic_mm": round(r["rho_vesic_mm"], 2),
            "FSL_min": round(r["fsl_min"], 3),
            "muestras_licuables": r["n_licuables"],
            "Qserv_tnf": round(r["Qserv"], 2),
            "alpha_distorsion": f"1/{int(round(r['alpha_den']))}",
            "cumple_RNE": r["cumple"],
        }
        ruta_def = os.path.join(os.path.dirname(os.path.abspath(__file__)), "salidas", "datos", "escenario_exportado.csv")
        if self._window:
            import webview
            sel = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename="escenario_pilotes.csv",
                                                  file_types=("CSV (*.csv)",))
            if not sel:
                return {"ok": False, "cancelado": True}
            ruta_def = sel[0] if isinstance(sel, (list, tuple)) else sel
        with open(ruta_def, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(fila.keys()))
            w.writeheader()
            w.writerow(fila)
        with self._lock:
            self._log(f"Escenario exportado a {ruta_def}")
            return {"ok": True, "ruta": ruta_def, "logs": list(self._logs)}
