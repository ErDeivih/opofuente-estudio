# Opofuente

Academia personal para preparar Técnico Auxiliar de Informática de la Administración del Estado y
Técnico de Soporte Informático de Castilla y León. Permite estudiar por temas, hacer tests y
simulacros, resolver supuestos y repasar con FSRS. La corrección enlaza al apartado del temario y
permite abrirlo junto a la pregunta. La aplicación Android sincroniza la biblioteca por Wi-Fi y
permite estudiar sin conexión.

## Edición actual

El corte del 7 de diciembre de 2026 incluye 66 temas de temario en PDF, 15.774 preguntas puntuables
con explicación, 100 supuestos interactivos y 40 supuestos escritos. Este repositorio publica el
código de la web y de Android, el visor, la biblioteca editorial y las herramientas. La edición de
estudio con sus bancos, PDFs y originales se mantiene en un espacio de trabajo privado.

En el proyecto local completo, abre **`Abrir academia.bat`** para estudiar o **`Abrir biblioteca.bat`**
para usar el lector y la bandeja de recursos. Consulta [la guía de estudio y publicación](ESTUDIO.md),
[desarrollo y migración](DESARROLLO.md) y el [relevo del proyecto](RELEVO-OPOFUENTE.md).

[Presentación en el portfolio](https://erdeivih.github.io/proyectos/opofuente/)

## Academia anterior

Abre `app/index.html` o sigue el enlace **Academia anterior** del menú local. Las cifras y pantallas
de las siguientes secciones corresponden a esa aplicación.

| Pestaña | Qué hace |
|---|---|
| **Temario** | 32 temas en texto limpio con índice lateral. Cada tema lleva su material complementario plegado y se puede imprimir. |
| **Resumen** | Resumen, esquema, datos que más se preguntan, definiciones y trampas. |
| **Tests** | Por bloque, por tema y por materia; **exámenes completos por convocatoria**; y **modo examen** de 80 preguntas y 60 minutos. |
| **Banco** | Buscador sobre todas las preguntas, con su respuesta marcada y su explicación. |
| **Supuestos** | 20 casos prácticos con la explicación de cada respuesta. |
| **Repaso** | Anki y preguntas cortas con *la sabía / no la sabía*; teclas 1 y 2. |
| **Progreso** | Aciertos por tema, temas abiertos y test de tus propios fallos. |

Atajos en los tests: `1`-`4` responden, `Intro` pasa a la siguiente.

## Qué hay dentro

| Material | Cantidad |
|---|---|
| Preguntas | 4.871 (4.081 jugables) |
| Clave oficial | 3.543 |
| Respuesta propuesta | 538 |
| Explicaciones | más de 2.500 y subiendo |
| Temas de temario | 32 (Bloque 2: 5 · Bloque 3: 9 · Bloque 4: 10 · Bloque 1: 8) |
| Supuestos prácticos | 20 con 538 preguntas |
| Preguntas cortas | 532 |
| Tarjetas de Anki | 2.142 |
| Recursos catalogados en `entrada/` | 437 |

Fuentes: cuadernillos propios, banco "TESTS PRIMER EXAMEN", app EstudiaTAI, 316 PDF de
baquedano.es (TAI y grupo C de decenas de convocatorias), apuntes propios y los documentos
legales del escritorio.

## Estructura

```
app/index.html              la aplicación entera
datos/catalogo.js           bloques y temas
datos/temario/<tema>.js     un fichero por tema (carga al abrirlo)
datos/preguntas.js          banco de test
datos/supuestos.js          supuestos prácticos
datos/cortas.js             preguntas cortas
datos/resumenes2.js         resúmenes (la app lee este fichero)
datos/materias.js           materias jurídicas del Bloque 1
datos/ampliaciones.js       material complementario por tema y bloque
datos/anki.js               tarjetas
datos/fuentes/*.txt         texto extraído de todos los recursos
entrada/                    carpeta de descargas
```

## Regenerar

Ver `TRASPASO.md`, sección de generadores. El orden importa:

1. `temario_pdf.py` → `publicar_temario.py`
2. `preguntas_test.py`, `banco_preguntas.py`, `importar_estudiatai.py` → `construir_todo.py`
3. `bajar_baquedano.py` → `corpus_web.py` → `integrar_web.py` → `recuperar_bloques.py` →
   `aplicar_ocr_claves.py` → `clasificar_pendientes.py` → `reclasificar_b1.py`
4. `depurar_banco.py` → `dedupe_ocr.py` → `muestras` y `merge_explicaciones.py`
5. `node herramientas/test_datos.js` (contrato de datos y los 32 temas) y `node herramientas/test_vistas.js` (las once pantallas pintan contenido) al final, siempre.

## Reglas de trabajo

1. Los ids de pregunta son `sha1(enunciado)`: **no cambies el enunciado** o sus explicaciones
   quedan huérfanas.
2. Una respuesta que no viene de la plantilla oficial se marca como propuesta o dudosa; nunca se
   hace pasar por oficial.
3. `construir_todo.py` se niega a reconstruir el banco si ya hay preguntas integradas (borraría
   miles de preguntas y todas las explicaciones). Solo con `--forzar`.
4. **Cuidado con las barras invertidas al escribir el JS de la app**: usa `String.fromCharCode(10)`
   y evita regex con clases de escape.
5. Los resúmenes se publican en `datos/resumenes2.js`; `resumir.py` está retirado.
