# GeoPilotesIA — Aplicación de Escritorio Geotécnica con IA (NTE E.050 / E.030)

Aplicación de escritorio en Python (`PyWebView` + `scikit-learn`) para el análisis de cimentaciones profundas en suelos licuables y modelación sustituta mediante IA (**1ACI0707 – Segunda Entrega DD1, Chimbote**).

## Ejecución
**Windows y navegador (recomendado):** extraer todo y abrir `ABRIR_EN_NAVEGADOR.bat`. La interfaz se abre automáticamente en `http://127.0.0.1:8766`. Mantener abierta la consola CMD. Esta dirección solo funciona en el propio equipo.

**Corrección académica realizada:** ecuación `CRR_7.5` de Youd et al. (2001): último sumando `+1/200` (no `-1/200`), según la PPT de la profesora. Para `(N1)60,CS >= 30` se mantiene la convención de clase `CRR_7.5 = 0.60`. Se actualizó el mínimo FSL del caso base a aproximadamente 0.636; permanecen nueve muestras saturadas por debajo de FSL 1.25. El modelo de IA incluido se volvió a entrenar con la fórmula corregida.

**Alcance:** la aplicación representa un grupo local de 1 a 4 pilotes con encepado/cabezal y carga por columna; NO representa el cálculo completo de una platea general sobre la totalidad de los pilotes de un edificio de 7 pisos. Los coeficientes, eficiencia de grupo y asentamientos son aproximaciones académicas. La alta precisión del modelo de IA sobre datos sintéticos no constituye validación geotécnica de campo.

- **Windows (doble clic):** `Ejecutar_GeoPilotesIA.bat`
- **Consola Python:**
  ```bash
  pip install -r requirements.txt
  python main.py
  ```
- **Entrenamiento y validación por consola (sin GUI):**
  ```bash
  python main.py --train
  ```

## Arquitectura
```
GeoPilotesIA/
├── main.py                      # Lanzador PyWebView (GUI), --train (CLI) y --web (HTTP)
├── api.py                       # Puente js_api: evaluación, diálogos nativos y entrenamiento en hilo
├── Ejecutar_GeoPilotesIA.bat    # Lanzador directo en Windows
├── requirements.txt
├── datos_base/chimbote_dd1.json # Proyecto editable del informe DD1
├── core/                        # Motor físico puro en Python
│   ├── proyecto.py              # Carga/guardado JSON, validación e importación SPT (.csv)
│   ├── licuefaccion.py          # SPT (CE, CR, CN) + Seed–Idriss + Youd (2001)
│   ├── capacidad.py             # Meyerhof, Aoki–Velloso, Décourt–Quaresma, Converse–Labarre, Q(z)
│   ├── asentamientos.py         # Zapata equivalente (D=L), Vesic (1977) y curva Q–ρ
│   ├── normativa_peru.py        # Auditoría oficial RNE: NTE E.050 (Tablas 8 y 9) y NTE E.030 (Z, S)
│   └── motor.py                 # Orquestador evaluar_vector / evaluar_proyecto
├── ia/entrenador.py             # Dataset, RandomForest + MLP (CV-5), permutación, Monte Carlo y figuras
├── ui/                          # Interfaz de escritorio (8 módulos secuenciales + inspector + consola)
└── salidas/                     # datos/ (.csv), figuras/ (300 dpi) y modelo/ (mejor_modelo.joblib)
```

## Validación caso base (Chimbote DD1)
`NF = 2.00 m`, `a_max = 0.40 g`, `P_col = 94.08 tnf`, `B = 0.50 m`, `grupo 1×2`, `E_s = 50 MPa`:
- `FSL_min = 0.636` (`9/16` muestras licuables)
- Meyerhof: `Q_adm,est,ind = 239.40 tnf` · `Q_adm,sis,ind = 241.76 tnf` · `η = 0.922` · `Q_adm,sis,grupo = 445.82 tnf`
- Aoki–Velloso: `Qp = 582.86 tnf`, `Qf = 440.51 tnf` · Décourt–Quaresma: `Qp = 495.00 tnf`, `Qf = 379.00 tnf`
- Asentamiento grupo zapata equivalente `ρt = 7.76 mm` · Vesic individual `= 2.58 mm`

## Modelo entregado en esta versión
El paquete incluye un MLP **reentrenado con 1,600 escenarios sintéticos**, 120 árboles para la comparación RF y validación cruzada de cinco pliegues. Para repetir el entrenamiento puede ejecutarse `python REENTRENAR_MODELO.py`, o usar el módulo de entrenamiento de la interfaz. Actualizar los resultados del informe y el guion de exposición si cambian las métricas.
