# GeoPilotesIA — publicación para el grupo

Aplicación educativa para mostrar resultados de un grupo local de pilotes (1–4). No calcula una platea pilotada completa ni reemplaza una verificación de ingeniería.

## Ejecución pública

- Instalar: `pip install -r requirements_navegador.txt`
- Iniciar: `python servidor_publico.py`
- Se expone el puerto definido por `PORT` (por defecto `10000`) en `0.0.0.0`.
- En Render, usar el archivo `render.yaml` como referencia.

## Seguridad y funcionalidad

Cada navegador recibe un estado de proyecto independiente mediante cookie HTTP. Solo se exponen los cálculos y visualizaciones. No se permiten importaciones, guardados a disco, entrenamientos públicos ni exportaciones al servidor. Las sesiones se pierden al reiniciar el servicio.

## Requisitos académicos

Los resultados se basan en un modelo simplificado y escenarios sintéticos; reportar hipótesis y validar que los cálculos del informe sean consistentes.
