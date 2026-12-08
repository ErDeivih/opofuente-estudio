# Desarrollo de Opofuente

Opofuente es una aplicación privada de estudio para TAI y Técnico de Soporte Informático de Castilla y León. El repositorio público contiene el código de la web, el proyecto Android y las herramientas de construcción. Los bancos editoriales, el fondo documental, los originales y los artefactos de distribución se mantienen en el espacio de trabajo local.

## Abrir el proyecto completo en Windows

La carpeta de trabajo es `E:/Proyectos/Opofuente`. Con la biblioteca local generada, ejecuta `Abrir academia.bat` y abre `http://127.0.0.1:8765/app/estudio.html`. La biblioteca con bandeja se abre con `Abrir biblioteca.bat`.

Para preparar otra máquina, incorpora el fondo de trabajo y la publicación desde una copia privada. El código está en `app`, `android`, `herramientas` y `biblioteca`. Las carpetas locales `datos`, `app/estudio-datos`, `biblioteca/pdf` y `publicacion` aportan la biblioteca y los artefactos. Las fotos y los informes incluyen procedencia y rutas históricas. Para cambiar el origen de las fotos, configura `OPOFUENTE_ESCANEO_LIBROS` con la ruta del proyecto de escaneo.

Usa Python 3.12 para la publicación y Playwright con Edge para las pruebas de navegador. La compilación de PDFs usa XeLaTeX. La compilación Android usa Java 17 y Android SDK 35. El emparejamiento y la firma de la APK se conservan en el perfil local del usuario.

    python -B -X utf8 herramientas/publicar_estudio.py
    python -B -X utf8 herramientas/probar_publicacion.py
    python -B -X utf8 -m pytest -q herramientas
    python -B -X utf8 herramientas/probar_descargas_tablet.py
    python -B -X utf8 herramientas/empaquetar_estudio.py --con-pdf

La guía de uso está en [ESTUDIO.md](ESTUDIO.md). El [relevo del proyecto](RELEVO-OPOFUENTE.md) documenta el inventario, las decisiones editoriales y el trabajo pendiente. Sus enlaces al fondo requieren la copia local completa.
