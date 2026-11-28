"""Punto de entrada único de GeoPilotesIA.
Modos:
  python main.py                  -> Abre la aplicación de escritorio nativa (PyWebView)
  python main.py --train          -> Valida el caso base, entrena IA y genera figuras 300 dpi
  python main.py --web --port N   -> Inicia puente HTTP local sobre el mismo GeoApi (para pruebas)
"""
import argparse
import functools
import http.server
import json
import os
import sys
import threading
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.proyecto import cargar_proyecto
from core.motor import evaluar_proyecto
from ia.entrenador import entrenar_todo


def validar_caso_base():
    proy = cargar_proyecto()
    ev = evaluar_proyecto(proy, regimen="sismico")
    r = ev["resumen"]
    mets = ev["cap"]["metodos"]
    assert abs(r["fsl_min"] - 0.6362743) < 0.002, r["fsl_min"]
    assert r["n_licuables"] == 9, r["n_licuables"]
    assert abs(r["Q_adm_est_ind"] - 239.40) < 0.05, r["Q_adm_est_ind"]
    assert abs(r["Q_adm_sis_ind"] - 241.76) < 0.05, r["Q_adm_sis_ind"]
    assert abs(mets[1]["Qp"] - 582.86) < 0.05 and abs(mets[1]["Qf_est"] - 440.51) < 0.05
    assert abs(mets[2]["Qp"] - 495.00) < 0.05 and abs(mets[2]["Qf_est"] - 379.00) < 0.05
    assert abs(r["eta"] - 0.9220) < 0.001
    assert abs(r["Q_adm_sis_grupo"] - 445.82) < 0.05
    assert abs(r["rho_t_mm"] - 7.76) < 0.02
    assert abs(r["rho_vesic_mm"] - 2.58) < 0.02
    print(f"[Validación OK] FSL_min={r['fsl_min']:.3f} | Q_adm,sis,ind={r['Q_adm_sis_ind']:.2f} tnf | "
          f"eta={r['eta']:.3f} | Q_adm,sis,grp={r['Q_adm_sis_grupo']:.2f} tnf | "
          f"rho_t={r['rho_t_mm']:.2f} mm | Vesic={r['rho_vesic_mm']:.2f} mm")


def run_web(port):
    from api import GeoApi
    api = GeoApi()
    ui_dir = os.path.join(ROOT, "ui")

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=ui_dir, **kwargs)

        def do_POST(self):
            if not self.path.startswith("/api/"):
                self.send_error(404)
                return
            fn_name = self.path[5:]
            metodos = {"get_estado_inicial", "evaluar", "simular_onda_sismica",
                       "actualizar_proyecto", "restablecer_proyecto", "sensibilidad_2d",
                       "superficies_3d", "iniciar_entrenamiento", "estado_entrenamiento",
                       "ejecutar_montecarlo", "exportar_figuras", "exportar_csv_escenario", "meta_build"}
            fn = getattr(api, fn_name, None) if fn_name in metodos else None
            if fn is None:
                self.send_error(404)
                return
            ln = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(ln).decode("utf-8") if ln else "[]"
            args = json.loads(raw)
            res = fn(*args) if isinstance(args, list) else fn(**args)
            body = json.dumps(res, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"Modo web activo en {url}")
    print("Mantenga esta ventana abierta mientras utilice GeoPilotesIA.")
    threading.Timer(1.3, lambda: webbrowser.open(url)).start()
    srv.serve_forever()


def run_desktop():
    import webview
    from api import GeoApi
    api = GeoApi()
    if api._paquete_ia is None:
        validar_caso_base()
        api._paquete_ia = entrenar_todo(api._proy)
    ui_path = os.path.join(ROOT, "ui", "index.html")
    win = webview.create_window(
        "GeoPilotesIA — Análisis Geotécnico y Simulación IA (NTE E.050 / E.030)",
        url=ui_path,
        js_api=api,
        width=1420,
        height=880,
        min_size=(1160, 720),
        background_color="#F5F6F8",
    )
    api.set_window(win)
    webview.start()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", action="store_true", help="Valida caso base, entrena IA y genera figuras")
    ap.add_argument("--web", action="store_true", help="Sirve la UI conectada al puente Python por HTTP local")
    ap.add_argument("--port", type=int, default=8766)
    args = ap.parse_args()

    if args.train:
        validar_caso_base()
        paq = entrenar_todo(cargar_proyecto())
        for m in paq["metricas"]:
            print(f"  {m['Modelo']:12s} {m['Salida']:20s} R2={m['R2']:.4f} RMSE={m['RMSE']:.4f} CV5={m['R2_cv5']:.4f}")
    elif args.web:
        validar_caso_base()
        run_web(args.port)
    else:
        run_desktop()
