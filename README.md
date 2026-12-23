<h1 align="center"><img src="mira_cursor/examples/Pixel.png" width="36" alt=""> MiraInk <sup>0.9</sup></h1>

<p align="center"><strong>Miras y cursores personalizados para los pinceles de Krita</strong><br>
Krita 5.3 y 6 · Windows, Linux y macOS · Español e inglés</p>

<p align="center"><strong>Español</strong> · <a href="README.en.md">English</a></p>

![Once miras de MiraInk y el cursor Pixel sobre fondos claros y oscuros](docs/styles.png)

**MiraInk** marca dónde empieza el trazo con una mira de alto contraste o una imagen PNG. Podés guardar varias, elegir una para cada pincel y cambiar entre ellas con el teclado. El tamaño de la mira es independiente del grosor del pincel.

**Guía rápida**　 [Instalación](#instalar) · [Diseños](#disenos) · [Imágenes PNG](#imagenes) · [Pinceles](#pinceles) · [Atajos](#atajos) · [Compartir y respaldar](#archivos) · [Ayuda](#ayuda)

---

<a id="instalar"></a>
## 📦 Instalación

1. En **Releases** de este repositorio, descargá **`MiraInk-0.9.zip`**. El mismo ZIP sirve para los tres sistemas. Dejalo comprimido.
2. En Krita, abrí **Herramientas → Guiones (Scripts) → Importar complemento de Python…**, elegí el ZIP y reiniciá Krita.
3. En **Preferencias → Configurar Krita → Gestor de complementos de Python**, activá **MiraInk** y reiniciá Krita. En macOS, buscá las preferencias en el menú **Krita**.
4. Abrí un dibujo, apretá <kbd>B</kbd> y mové el cursor sobre el lienzo. Para personalizarlo, entrá en **Herramientas → Guiones → MiraInk…**.

MiraInk usa la versión de Qt incluida en Krita. Necesitás una instalación de escritorio con el gestor de complementos de Python. Si el ZIP todavía no está publicado, podés [generarlo desde el código fuente](#codigo).

> [!TIP]
> **Si ya usabas el complemento**, hacé una [copia de seguridad](#archivos) antes de actualizar. Al importar el ZIP, aceptá el reemplazo. MiraInk conserva los identificadores de las configuraciones, los atajos y los archivos `.mira` anteriores.

<details>
<summary><b>Instalación manual y carpetas de recursos</b></summary>

Usá `MiraInk-0.9-manual.zip` si falla el importador o faltan los atajos. Abrí **Preferencias → Gestionar recursos → Abrir carpeta de recursos** y cerrá Krita. La ubicación que muestra Krita tiene prioridad sobre estas rutas habituales.

| Sistema | Carpeta de recursos |
| --- | --- |
| Windows | `%APPDATA%\krita\` |
| Linux | `~/.local/share/krita/` |
| macOS | `~/Library/Application Support/Krita/` |

Descomprimí el ZIP manual en otra carpeta y copiá estos tres elementos a la carpeta de recursos. Conservá los demás archivos que ya haya en `actions` y `pykrita`.

```text
actions/mira_cursor.action
pykrita/mira_cursor.desktop
pykrita/mira_cursor/
```

Volvé a abrir Krita y seguí el paso 3. Los nombres internos `mira_cursor` mantienen la compatibilidad con instalaciones anteriores.

[Guía de instalación de Krita](https://docs.krita.org/en/user_manual/python_scripting/install_custom_python_plugin.html) · [Carpeta de recursos](https://docs.krita.org/en/reference_manual/resource_management.html)

</details>

---

<a id="disenos"></a>
## 🎯 Diseños y visibilidad

Elegí una forma y pasá el cursor sobre la vista previa para probarla en fondos claros y oscuros. **Guardar** aplica los cambios. Cada diseño recuerda sus ajustes y **Restablecer este diseño** reinicia solo la forma seleccionada.

![Panel de MiraInk con la mira Detalles, una estrella amarilla de siete puntas](docs/panel.png)

| Para conseguir… | Probá estos ajustes |
| --- | --- |
| Una mira tipo Counter-Strike | **Cruz**, color `#9DFF27`, tamaño de 41 px, grosor de 3 px y abertura de 5 px. Desactivá **Punto central** para dejar libre el centro. |
| Más contraste en fondos con muchos detalles | Activá **Contorno**. El borde se aclara o se oscurece según el color de la mira. |
| Un centro despejado para entintar | Elegí **Aro**, bajá el grosor y ajustá **Segmentos** para abrir espacios entre los arcos. |

**Color y tamaño.** Elegí una de las 36 muestras, abrí **Elegir…** o pegá un código HEX o RGB, como `#FF479B`, `0CF` o `rgb(157, 255, 39)`. El tamaño va de 17 a 95 px en valores impares para que el centro coincida con un píxel.

<details>
<summary><b>Qué podés ajustar en cada forma</b></summary>

| Diseño | Ajustes propios |
| --- | --- |
| Cruz | Abertura, puntas redondas y opción de ocultar el brazo superior. |
| Aro | Segmentos, longitud de los arcos y rotación cuando hay más de uno. |
| Mira | Radio del aro interior y separación de las cuatro marcas. |
| Rombo | Ancho y rotación. A 45° y con el ancho al 100 % forma un cuadrado. |
| Esquinas | Largo y separación de los brazos. |
| Estrella | De 3 a 12 puntas y radio interno. |
| Ángulo | Apertura y orientación. |
| Flechas | Ancho y distancia al centro. |
| Rayos | Cantidad de brazos y espacio central. |
| Polígono | De 3 a 12 lados. |
| Órbita | Cantidad de puntos y grosor. |

</details>

**Idioma.** Arriba a la derecha podés elegir **Español**, **English** o **Auto**. El modo automático usa español si Qt está en español e inglés en los demás casos. Guardá para recordar la elección en ese equipo.

---

<a id="imagenes"></a>
## 🖼️ Varias miras con imágenes PNG

1. Junto a **Configuración**, elegí **Nueva con PNG…**. En ventanas angostas aparece como **+ PNG…**.
2. Elegí `Aurora.png`, `Pixel.png` o un PNG estático de hasta **1024 × 1024 px y 2 MiB**. Poné un nombre a la mira.
3. Ajustá tamaño y opacidad. El punto blanco indica dónde pinta el pincel. Movelo con **Punta X** y **Punta Y** hasta que coincida con la punta de la imagen.
4. Pulsá **Guardar**. Para agregar otra mira después, repetí los pasos. Las dos quedan en **Configuración** con su nombre, su miniatura y sus propios ajustes.

| Acción | Resultado |
| --- | --- |
| **Nueva con PNG…** | Crea una mira independiente y conserva la anterior. |
| **Reemplazar PNG…** | Cambia la imagen de la configuración abierta y centra la punta. |
| **Quitar** | Quita la miniatura de esa configuración al guardar. |

MiraInk guarda una copia de hasta 128 × 128 px. Podés mover el archivo original después de guardar.

<details>
<summary><b>Ver el panel compacto con una imagen</b></summary>

![Panel compacto con el cursor Pixel, el botón + PNG y los ajustes de la punta](docs/compact.png)

En ventanas angostas, **Diseño** reúne todas las formas. **Guardar como…** aparece como **Duplicar…**, **Más** agrupa las opciones para renombrar y eliminar, y **Archivo** abre la importación y exportación.

</details>

---

<a id="pinceles"></a>
## 🖌️ Una mira para cada pincel

**Configuración** elige qué mira estás editando. **Pincel actual** indica qué mira se activa cada vez que seleccionás ese pincel.

1. Elegí **Cruz**, ajustala, pulsá **Guardar como…** y nombrala *Boceto*.
2. Achicá la cruz y volvé a elegir **Guardar como…**. Llamá *Tinta* a la nueva versión.
3. Con el pincel de boceto activo, elegí **Pincel actual → Usar siempre · Boceto** y guardá.
4. Volvé al lienzo, elegí el pincel para entintar y repetí el paso anterior con *Tinta*.

Varios pinceles pueden compartir una misma configuración. Si la editás, el cambio se aplica a todos. Si la renombrás, mantienen el vínculo. **Sin asignar** devuelve el pincel a **General**.

<a id="atajos"></a>
## ⌨️ Atajos de teclado

| Tecla o acción | Función |
| --- | --- |
| <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Av Pág</kbd> | Siguiente configuración con nombre. |
| <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Re Pág</kbd> | Configuración anterior. |
| **Acceso 1** a **Acceso 10** | Abrir una configuración con la combinación que le asignes. |
| **Volver a la mira del pincel** | Recuperar la asignación automática. |
| **Siguiente estilo** | Recorrer los diseños de General. Omite Imagen si no hay un PNG cargado. |
| **Activar** | Alternar entre MiraInk y el cursor habitual de Krita. |

Para asignar teclas, buscá **MiraInk** en **Configurar Krita → Atajos de teclado**. Cada configuración nueva recibe el primer acceso libre. Podés recorrer todas por orden de creación, incluso las que quedaron sin número. La selección temporal dura hasta que cambies de pincel o vuelvas a la asignación automática.

En macOS probá <kbd>⌘</kbd> + <kbd>⌥</kbd> con <kbd>Av Pág</kbd> o <kbd>Re Pág</kbd>. Si tu teclado no tiene esas teclas, elegí otras desde Krita.

---

<a id="archivos"></a>
## 📁 Compartir miras y hacer copias de seguridad

Abrí **Importar / exportar** o **Archivo** en el panel compacto. Para probar la importación, descargá la [colección de ejemplo](docs/MiraInk-demo.mira) con *Kiwi*, *Laguna*, *Nova* y *Aurora*. Elegí **Importar archivo…**, revisá las miras y pulsá **Guardar**.

| Opción | Qué incluye el archivo `.mira` |
| --- | --- |
| **Exportar mira actual…** | El diseño visible de la mira abierta y su imagen si corresponde. |
| **Exportar todas las miras con nombre…** | El diseño activo de cada configuración con nombre. |
| **Crear copia de seguridad…** | General, las configuraciones completas, todas las miniaturas, los vínculos y los accesos numerados. |

Las exportaciones incluyen los cambios pendientes y conservan los nombres. Al importar una colección compartida, las miras se agregan a las tuyas y los nombres repetidos reciben un número. Se conservan tus asignaciones y atajos.

> [!IMPORTANT]
> Los archivos `.mira` están sin cifrar. Para compartir, revisá los nombres y las imágenes y usá una opción de exportación. Las copias completas pueden incluir datos privados de pinceles e imágenes ocultas.

### Cambio de computadora

Guardá una copia de seguridad, instalá MiraInk y tus pinceles en el otro equipo y elegí **Importar archivo…**. Al confirmar la restauración se reemplaza todo el borrador, incluidos los cambios pendientes. Revisá el resultado antes de pulsar **Guardar**. Podés cerrar con **Cancelar** y descartar la restauración.

El idioma y las combinaciones de teclas se configuran en cada equipo. El límite es de **32 MiB** por archivo y por colección.

---

<a id="ayuda"></a>
## 🛠️ Solución de problemas

| Problema | Qué revisar |
| --- | --- |
| Falta el panel o los atajos | Activá MiraInk, reiniciá Krita y comprobá que `mira_cursor.action` esté en `actions/`. |
| No aparece **Pincel actual** | Abrí un dibujo y seleccioná un pincel. Si cambió su nombre o archivo, volvé a asignarlo. |
| Se ve un segundo círculo | Revisá el contorno del pincel en las preferencias de cursor de Krita. |
| La mira se oculta con Ctrl, Mayús o Espacio | Es una pausa temporal para tomar color, ajustar el pincel o mover el lienzo. |
| Aparece una cruz en vez del PNG | Recortá los márgenes transparentes o aumentá el tamaño de la mira. |
| **Guardar** está desactivado | Corregí el color HEX o RGB y revisá si el panel muestra un aviso de solo lectura. |

<details>
<summary><b>Recuperación de ajustes y desinstalación</b></summary>

Si falla el guardado, dejá el panel abierto, revisá el espacio y los permisos y volvé a intentar. Si otra instancia cambió los datos, anotá las ediciones pendientes y reiniciá Krita.

Las preferencias están en `mira_cursor_data` dentro de la carpeta de recursos. Antes de modificar esos archivos, cerrá Krita y copiá la carpeta completa en un lugar seguro.

- `config.json` contiene la última configuración y `config.previous.json` conserva la anterior.
- Si el plugin recuperó la copia anterior, revisala antes de guardar. El archivo dañado se conserva como `config.damaged-….json` si todavía existe.
- En modo de solo lectura, verificá los permisos y la versión del plugin. Si hace falta, restaurá una copia válida como `config.json`. Si ambas copias están dañadas, usá un respaldo externo.

Para desinstalar, desactivá MiraInk, cerrá Krita y eliminá solo los tres elementos de la instalación manual. La carpeta de datos queda disponible para una reinstalación.

</details>

Para informar un error, indicá la versión de Krita, el sistema operativo, los pasos para reproducirlo y el resultado. Evitá incluir rutas personales, copias de seguridad o dibujos privados.

<a id="codigo"></a>
## 🧰 Paquetes y pruebas

<details>
<summary><b>Generar los ZIP y verificar las descargas</b></summary>

Abrí una terminal en la raíz del código fuente. El empaquetado usa la biblioteca estándar de Python 3.9 o posterior.

| Sistema | Generar los tres paquetes | Verificar el instalador desde `dist/` |
| --- | --- | --- |
| Windows · PowerShell | `python tools/build.py --release` | `Get-FileHash .\MiraInk-0.9.zip -Algorithm SHA256` |
| Linux | `python3 tools/build.py --release` | `sha256sum -c MiraInk-0.9.zip.sha256` |
| macOS | `python3 tools/build.py --release` | `shasum -a 256 -c MiraInk-0.9.zip.sha256` |

En Windows, compará la huella con la del archivo `.sha256` correspondiente. El paquete `MiraInk-0.9-source.zip` contiene el código fuente y las pruebas.

</details>

<details>
<summary><b>Probar PyQt5 y PyQt6 por separado</b></summary>

Usá un entorno virtual por versión de Qt. Instalá las dependencias con `python -m pip install -r requirements-dev.txt` para PyQt5 y `python -m pip install -r requirements-dev-qt6.txt` para PyQt6. En cada entorno, ejecutá `python -X faulthandler -m unittest discover -v`.

GitHub Actions usa Python 3.13 en Windows, Linux y macOS con Intel y Apple Silicon. En Ubuntu 24.04, PyQt6 también necesita `libegl1` y `libxkbcommon0`. Cuando pasan las pruebas de un envío o una ejecución manual, el flujo genera el artefacto **MiraInk-universal**. Descomprimilo para acceder al ZIP que importa Krita.

</details>

---

[Licencia GPL-3.0-or-later](LICENSE) · [English](README.en.md) · [Volver a la instalación ↑](#instalar)
