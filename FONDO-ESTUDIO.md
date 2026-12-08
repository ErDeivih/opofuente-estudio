# Opofuente · Estado y coordinación de las dos tareas

## Cómo comprobar la app

Espacio de trabajo `E:\Proyectos\Opofuente`. En Windows se abre desde el acceso directo
**Opofuente** del Escritorio o con `Abrir academia.bat`. La dirección local es
`http://127.0.0.1:8765/app/estudio.html`. El cliente moderno vive en `app/estudio.*`.
La interfaz histórica sigue en `app/index.html`. La aplicación está pensada para estudio privado.

La ficha del tema reúne lectura por apartados, resumen, esquema, recursos y práctica. La pregunta
muestra primero la explicación y el contexto breve. La lectura larga tiene su propio índice.
La práctica continua conserva los filtros y registra cada respuesta. El botón **Descargar para
estudiar sin internet** guarda el banco y los materiales en el navegador, junto con el progreso
local. La app utiliza un simulacro con corrección final y repaso FSRS.

## Inventario comprobado

| Fuente | Evidencia y estado |
| --- | --- |
| Drive, Escritorio y adjuntos | `informes/fondo-inventario.json`, `datos/fondo/catalogo.json` y `datos/fondo/cola.json`. Se registraron 20 ZIP y 14.056 apariciones de archivos, contando sus distintas ubicaciones. El cruce detectó 286 grupos que aparecen en más de un origen por tamaño y CRC. |
| Escritorio | `C:\Users\David\OneDrive\Escritorio`. Se seleccionaron las carpetas académicas de la captura y los nombres sueltos identificados. Hay 198 apariciones registradas. |
| Telegram | `informes/fondo-telegram.json` y `datos/fondo/telegram`. Cuatro exportaciones y 152 páginas HTML. Los candidatos llevan identificador de mensaje y página. La detección de candidatos usa vocabulario académico y necesita cotejo. |
| Extracción local | `datos/fondo/extracciones` contiene 487 resultados reanudables de esta pasada. Hay 79 documentos con páginas aún pendientes de OCR y archivos sin texto o con problemas de lectura. Consulta `informes/fondo-extraccion-*.json` y el estado individual antes de relanzar una tarea. |
| Fotografías | `E:\Armadanzas\escaneo-libros\data\books` e `informes/inventario-estudio.json`. Los lotes principales son `bloque1y2`, `bloque3`, `bloque4`, `sup4` y `cuestionarios`. Cuenta páginas, no solo capturas. Las correspondencias exactas de algunos lotes antiguos figuran en `informes/capturas-equivalentes.json`. |
| Supuestos fotografiados | `datos/fondo/supuestos-fotos.json` contiene pares de pregunta y solución candidatos, con fotos de ambos lados. Cinco selecciones cotejadas se integran desde `datos/estudio-supuestos-fotos.json`. La aplicación ofrece esos cinco casos y dos ejercicios de subnetting. |
| Baquedano | `informes/fondo-web.json` y `datos/fondo/baquedano.json`. La tabla auditada tenía 259 enlaces a PDF. Se localizaron 258 y una URL respondió 404. La web incluye algunos solucionarios atribuidos a IA. [Índice de grupo C](https://www.baquedano.es/grupo_C.html) |
| Astrocuestión | `datos/fondo/astrocuestion.json`. Se encontraron 59 tests, con 1.348 preguntas de cuatro opciones extraídas de 56 páginas. Tres páginas requieren una revisión de formato. El campo `source_key` representa la opción marcada por el sitio. [Astrocuestión](https://artulance.github.io/astrocuestion/) |
| Castilla y León | `datos/fondo/cyl-programas.json` incluye los programas oficiales publicados en noviembre de 2026, con 32 temas de Soporte Informático y 80 de Técnico Superior. El programa anterior de 81 temas sigue identificado como histórico. |
| Examen de Soporte 2026 | `datos/fondo/cyl-soporte-examen-2026.json` contiene el primer ejercicio y su clave definitiva cotejada. Se ofrecen 80 preguntas, 97 minutos y penalización de un cuarto. La pregunta 8 está anulada, se incluye la reserva 81 y la respuesta 4 es B. El segundo ejercicio está en `datos/c_all/C_ejer_2_libre_jcyl_2026.pdf`. |

El informe de cobertura del banco está en `informes/cobertura-estudio.json`. Los registros con
un índice de respuesta y los que tienen evidencia de una clave oficial son dos recuentos
diferentes. Conserva el dato documentado y el estado de procedencia al incorporar explicaciones.

## Flujo reanudable

1. **Catalogar.** `herramientas/catalogar_fondo.py` recorre el directorio bruto y el Escritorio.
   La cola enlaza cada contenido candidato con sus apariciones y el trabajo previo. Usa SHA-256
   para resolver coincidencias dudosas. La caché evita volver a leer cada archivo en cada pasada.
2. **Extraer.** `herramientas/extraer_fondo_estudio.py` guarda en `datos/fondo/extracciones` un
   resultado por contenido con fuente, SHA-256, método y páginas. Un texto localizado en otra
   ruta es evidencia de trabajo previo y todavía necesita control de calidad antes de publicarlo.
   El OCR usa Tesseract en castellano. Consulta `--help` para separar el trabajo por tipo,
   filtro y límite. `herramientas/ocr_cuestionarios.py` permite repetir el OCR por fotografía,
   página rectificada o pliego.
3. **Cotejar.** Compara la transcripción con los originales y conserva páginas, imágenes,
   tablas y contexto. Las soluciones se verifican por fuente, número, orden y texto de opción.
   Cuando una pregunta se anule o cambie en una plantilla definitiva, conserva la trazabilidad.
4. **Desarrollar.** Cada tema tiene su texto largo, resumen, esquema y materiales. Separa la
   versión del libro de las notas explicativas y de cualquier versión posterior de la norma.
   Identifica huecos concretos por apartado. En la biblioteca ya hay 18 lecturas largas y 47
   anexos existentes, incluido el desarrollo nuevo de Diseño de bases de datos.
5. **Publicar y probar.** `herramientas/publicar_estudio.py` compone los fragmentos de la app.
   Lee fichas de temario cotejadas desde `datos/fondo/aportes/temario`. Los nuevos lotes de
   preguntas de DeepSeek deben pasar por integración antes de sumarse al banco. Ejecuta
   `herramientas/empaquetar_estudio.py` para generar el ZIP del servidor privado.

## Coordinación

- [DeepSeek 1 · Archivo, OCR y temario](informes/DEEPSEEK-1-FONDO-Y-TEMARIO.md) posee los
  extractores locales, la comprobación visual de libros y la producción de fichas y esquemas TAI.
- [DeepSeek 2 · Exámenes, supuestos y plataforma](informes/DEEPSEEK-2-EXAMENES-Y-CASTILLA-Y-LEON.md)
  posee el carril web, los exámenes de Castilla y León, la corrección de supuestos y la integración en `app/estudio.*`.
- Ambos trabajan sobre los mismos originales en lectura. Escriben en directorios distintos.
  El segundo chat publica en la app los lotes del primero una vez verificado su contrato.
  El generador de explicaciones histórico sigue en su propio carril.
- Las exportaciones completas de Telegram, los archivos privados, las fotos sin seleccionar y
  las rutas absolutas de origen quedan en el fondo local. La publicación de la app utiliza solo
  material de estudio cotejado y sus referencias. GLM queda en espera.

## Comprobaciones de esta entrega

Se comprobó el arranque en Brave y la creación del acceso directo. En un perfil de prueba se
verificaron el filtro de Servicios web, el contexto de GQL, la lectura por capítulos y tablas,
la práctica continua, los siete supuestos y el simulacro de Soporte. Se descargó el banco y se
recargó la app con la red deshabilitada. También se comprobó la vista móvil y la integridad del ZIP.
