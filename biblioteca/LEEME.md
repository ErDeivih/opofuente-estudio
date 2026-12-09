# Biblioteca de Opofuente

Temario en PDF hecho con LaTeX para **TAI 2026** (34 temas, programa del BOE-A-2026-24839) y **Técnico de
Soporte Informático de la Junta de Castilla y León** (32 temas), con su lector en el navegador, el test de
cada tema con la explicación al momento y una bandeja para meter recursos nuevos.

## Abrirla

Doble clic en **`Abrir biblioteca.bat`** (raíz del proyecto). Se abre `http://127.0.0.1:8766/biblioteca/lector/`.
También se ve desde el servidor de la academia (`http://127.0.0.1:8765/biblioteca/lector/`), pero ahí la
bandeja no funciona porque necesita este servidor.

| Pestaña | Qué hace |
|---|---|
| Leer | El PDF del tema en el visor del navegador (buscar con Ctrl+F, índice lateral, descargar). |
| Test del tema | Repaso continuo con explicación inmediata. Prioriza los fallos anteriores. El selector permite incluir también las preguntas que aún están pendientes de explicación. |
| Recursos | Todo el fondo (Telegram, Drive, Escritorio, GitHub, Descargas) clasificado por tema y clase (test, plantilla, supuesto, temario, norma…). Se abren con un clic. |
| Bandeja | Suelta archivos o pega y arrastra enlaces públicos. Se guarda una copia, se comprueba si ya estaba en el fondo y se propone un tema. Al asignarlo se reconstruye su PDF. |
| Estado | Páginas por tema, huecos y buscador del inventario por nombre, origen, tema o estado. |
| Exámenes y supuestos | Cuestionarios oficiales, recorridos TAI 2026 II + III e II + IV, supuestos Rest28 y práctica de Soporte CyL. |

La convocatoria de ingreso libre de 2026 combina hasta 80 preguntas teóricas y un supuesto de 20 en un ejercicio de 120 minutos. Los casos de práctica se entrenan por separado, con 30 minutos orientativos por caso. Tras corregir, los enlaces abren el apartado acreditado del PDF, o el tema completo cuando no hay apartado asociado, y el test del tema.

La importación web admite PDF, HTML y texto públicos de hasta 20 MB. El HTML se guarda como texto extraído para revisión. La bandeja no transforma automáticamente un cuestionario en preguntas corregibles. Los archivos escaneados, enlaces con sesión y paquetes de preguntas requieren su flujo de extracción o validación.

## Inventario y archivo de originales

En **Estado → Inventario de fuentes** está el acceso a `informes/inventario-recursos.txt`. El detalle de archivos, miembros de ZIP, fuentes web, texto localizado, temas candidatos y usos está en `biblioteca/recursos/inventario-maestro.json`. Para actualizarlo, ejecuta lo siguiente.

~~~text
python -B biblioteca/herramientas/inventario_maestro.py
~~~

El inventario reutiliza las huellas de los archivos con el mismo tamaño y fecha y el texto y OCR ya registrados. Una coincidencia por tamaño y CRC32, frecuente dentro de los ZIP, queda como candidata hasta que se valide por SHA-256. La bandeja muestra coincidencias exactas y usos previos cuando ya constan en el inventario. Una sugerencia de tema se distingue de una fuente asignada.

En `biblioteca/recursos/por-tema/` se guardan los legajos de trabajo con procedencia, texto aprovechable y pendientes. Para reconstruir los legajos a partir del inventario actual:

~~~text
python -B biblioteca/herramientas/reunir_fuentes_tema.py --todo
~~~

El archivo de retirada está en `borrar/`. Los registros `biblioteca/recursos/archivo-originales.json` y `biblioteca/recursos/archivo-carpetas.json` enlazan las rutas anteriores con sus copias. La biblioteca resuelve los enlaces a la copia de trabajo en el proyecto. Las fichas de `biblioteca/recursos/incorporados-locales.json` indican el tema, la lectura y si queda OCR por comprobar. El cotejo de `Todos los mazos.txt` se actualiza con `python -B biblioteca/herramientas/auditar_anki.py` y deja los IDs pendientes en `informes/cotejo-anki-todos-los-mazos.json`.

## Adjuntos de estudio de Telegram

Selecciona los adjuntos que puedas reutilizar y guárdalos en una carpeta local. Si quieres conservar el tema de origen, coloca los archivos en una subcarpeta con el nombre de ese tema. El catálogo conserva la ruta relativa y comprueba la identidad SHA-256. El comparador trabaja con los adjuntos, deja fuera el historial de mensajes y registra las coincidencias en `informes/telegram-lote-local.json`.

~~~text
python -B biblioteca/herramientas/catalogar_lote_telegram.py "C:\ruta\adjuntos-seleccionados"
~~~

Con la biblioteca abierta, añade `--incorporar` para enviar los archivos nuevos a su bandeja local. Desde allí se pueden revisar y asignar. Si el resultado indica que un archivo figura en el inventario, consulta su estado de uso y los temas que ya tiene asociados.

## Qué lleva cada PDF de tema

Portada con el epígrafe oficial (y la novedad de 2026 si la hay) · índice · repaso de un vistazo ·
*Esquema y claves* (cuando hay redacción propia) · *Lo más preguntado* (lo marcado en rojo en los apuntes
OEP26) · esquema del tema en cajas · mapas mentales de Alfon · desarrollo propio · resumen esencial de Alfon
(lo resaltado = lo que más cae) · desarrollo completo de gabrilov/tai (IA, contrastar) con los apuntes OEP26
de Sergio (Zoro TAI), que conservan el rojo y el amarillo · ampliaciones de material complementario · test
de práctica · hasta 80 preguntas oficiales con soluciones explicadas opción por opción.

El estilo vive en `plantilla/opo.sty` (cajas `clave`, `definicion`, `trampa`, `recuerda`, `nota`, `dato`,
`repaso`; resaltador `\hl`, rojo `\opoimp`, cabecera con el tema y la parte, pie con página x de y).

Los temas de Castilla y León reutilizan los temas TAI que los cubren y avisan en rojo de lo que falta
(organización informática autonómica, supercomputación, servidores Windows y Outlook). Constitución,
Estatuto, Administración autonómica, función pública, convenio laboral, prevención, ITIL 4 y licencias
de software cuentan con desarrollo propio. En los temas con test nuevo se incluyen preguntas explicadas.

## Cómo crece (iterativo)

1. **Recurso nuevo** → bandeja (o, para fuentes grandes, copiar a `fuentes/` y añadirlo en
   `programas/fuentes-por-tema.json`).
2. `python -B biblioteca/herramientas/construir_temario.py [tema…]` recompila solo lo que cambió.
3. `python -B biblioteca/herramientas/catalogar_recursos.py --carpeta RUTA` vuelve a clasificar el fondo.
4. `python -B biblioteca/herramientas/importar_preguntas.py` reimporta los bancos externos.
5. Redacción propia: `propio/<tema>.tex` (desarrollo) y `propio/<tema>-claves.tex` (esquema y claves) con las
   cajas `clave`, `definicion`, `trampa`, `recuerda`, `dato` y los estilos TikZ de `plantilla/opo.sty`.
6. Apuntes Word con rojo y amarillo (OEP26): `python -B -X utf8 biblioteca/herramientas/cotejar_apuntes_nuevos.py`
   mide cuánto recoge ya cada tema y `incorporar_apuntes_oep26.py <b1.docx> <b2.docx> <b3.docx> <b4.docx>` los
   convierte por tema a `fuentes/apuntes-oep26/` conservando el color y genera «Lo más preguntado».
7. Material en bruto: `buscar_huecos_bruto.py` localiza pasajes de teoría que el PDF de un tema no cubre y
   `ampliar_temarios_modelos.py` redacta fichas (Hydrogen), exige una cita literal del pasaje y las pasa por un
   segundo modelo (Haiku) que debe aceptar que están apoyadas, son pertinentes y nuevas. Las aceptadas quedan en
   `fuentes/ampliaciones-bruto/<tema>/ampliaciones.tex`.

## Reglas

- Los bancos y el lector se mantienen en `biblioteca/`. Los informes viven en `informes/` y las copias verificadas de originales fuera de la raíz servida.
- Se retira un original cuando su uso está documentado y su copia archivada supera la comprobación SHA-256. El registro conserva la ruta anterior.
- `preguntas/oficiales-tai-acidclaw.json` marca con `enApp` las preguntas que ya estaban en la academia; las
  1.350 restantes son nuevas y pueden integrarse en el banco por el carril que publica (Encargo 2).

## Fuentes y licencias

- Apuntes de Alfon (temario compartido en Telegram).
- Apuntes OEP26 de Sergio (Zoro TAI), bloques 1 a 4: terceros, derechos sin verificar; solo estudio privado, con
  crédito, y no se publican en el repositorio.
- [gabrilov/tai](https://github.com/gabrilov/tai), MIT, redactado con IA.
- [AcidClawX41/OpoTAI-Entrenador-Oposicion-TAI](https://github.com/AcidClawX41/OpoTAI-Entrenador-Oposicion-TAI),
  GPL-3.0: exámenes oficiales TAI 2015-2025 anotados.
- Otros repositorios en `fuentes/github/` (exámenes GSI/TAI, flashcards, bancos) como material de consulta.
- Uso personal de estudio.
