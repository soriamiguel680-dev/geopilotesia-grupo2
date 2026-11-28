"""Reentrena IA con la correlación CRR corregida; editar los parámetros si se requiere."""
from core.proyecto import cargar_proyecto
from ia.entrenador import entrenar_todo
if __name__ == '__main__':
    paquete=entrenar_todo(cargar_proyecto(),n_muestras=1600,n_arboles=120,seed=42,cb=lambda pct,msg:print(f'{pct}% {msg}',flush=True))
    print('ENTRENAMIENTO COMPLETADO:', paquete['nombre'],paquete['config'],flush=True)
    for m in paquete['metricas']:
        print(m,flush=True)
