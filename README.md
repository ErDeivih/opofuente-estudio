# Opofuente

Academia personal para preparar Técnico Auxiliar de Informática de la Administración del Estado (TAI, C1) y
Técnico de Soporte Informático de Castilla y León. Se estudia haciendo preguntas seguidas: cada corrección
trae la explicación y el apartado exacto del temario, que se abre junto a la pregunta. Está pensada para una
tablet Android en horizontal y funciona sin conexión.

## Qué hace

- Test por programa, bloque, tema o concepto, tandas nuevas y rápidas, y simulacros con corrección final.
- Repaso de fallos con FSRS, preguntas afines y pista antes de contestar.
- Supuestos interactivos que se pueden dejar y retomar, y supuestos escritos con solución orientativa.
- Visor de PDF con lectura continua, zoom táctil y búsqueda, junto a la pregunta.
- Biblioteca sin conexión: la APK Android se sincroniza con el PC por Wi‑Fi.

## Edición actual

Corte del 8 de diciembre de 2026: 66 temas en PDF (34 de TAI y 32 de Soporte CyL), 15.774 preguntas puntuables
con explicación, 100 supuestos interactivos (1.698 preguntas) y 40 supuestos escritos (264 ejercicios).

Este repositorio publica **solo código**: la web (`app`), el proyecto Android (`android`), el lector editorial y
las plantillas (`biblioteca`) y las herramientas de publicación (`herramientas`). Los bancos, los PDF, el fondo
documental, las fotos, los informes y los originales viven en el espacio de trabajo privado y no están aquí.

## Dónde mirar

| Para | Documento |
|---|---|
| Reglas de trabajo y puertas de calidad | [AGENTS.md](AGENTS.md) |
| Estudiar, publicar y probar la academia | [ESTUDIO.md](ESTUDIO.md) |
| Arrancar el proyecto, migración y comandos | [DESARROLLO.md](DESARROLLO.md) |
| Fuentes, inventario y flujo del fondo documental | [FONDO-ESTUDIO.md](FONDO-ESTUDIO.md) |
| Historia, decisiones y trabajo pendiente | [RELEVO-OPOFUENTE.md](RELEVO-OPOFUENTE.md) |
| Qué quiere David de la plataforma | [ESPECIFICACION.md](ESPECIFICACION.md) |

[Presentación en el portfolio](https://erdeivih.github.io/proyectos/opofuente/)

## Arranque rápido (Windows)

En el espacio de trabajo completo, `Abrir academia.bat` abre la academia en
`http://127.0.0.1:8765/app/estudio.html` y `Abrir biblioteca.bat` abre el lector editorial. Publicar y comprobar:

    python -B -X utf8 herramientas/publicar_estudio.py
    python -B -X utf8 herramientas/probar_publicacion.py
    python -B -X utf8 -m pytest -q herramientas
    python -B -X utf8 herramientas/probar_descargas_tablet.py
    python -B -X utf8 herramientas/empaquetar_estudio.py --con-pdf
