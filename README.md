# anna-recovery

Herramienta CLI de análisis forense **en modo solo lectura** sobre datos locales
de Brave Browser (Chromium) para recuperar información relacionada con una lista
de Anna's Archive (por defecto `4qdbQyE`).

- Python 3.11+ · macOS, Windows y Linux
- Sin dependencias obligatorias (solo stdlib)
- `brotli` es **opcional**: sin él, los cuerpos HTTP comprimidos en brotli no se
  decodifican (gzip/deflate sí). Para instalarlo: `pip install Brotli`

## Uso

**macOS / Linux**

```bash
python3 main.py --profile "$HOME/Library/Application Support/BraveSoftware/Brave-Browser/Default" --list-id 4qdbQyE
```

**Windows** (CMD / PowerShell)

```
py main.py --profile "%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\Default" --list-id 4qdbQyE
```

Si no se indica `--profile`, se autodetectan los perfiles de Brave:

- **macOS**: `~/Library/Application Support/BraveSoftware/Brave-Browser/Default` (y `Profile *`)
- **Windows**: `%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\Default` (y `Profile *`)
- **Linux**: `~/.config/BraveSoftware/Brave-Browser`

> Recomendado: cerrar Brave antes de analizar el perfil original, o pasar como
> `--profile` una copia del directorio del perfil. La herramienta nunca
> escribe sobre las fuentes: `History` se copia a un temporal antes de abrirlo.
>
> **Windows**: Brave mantiene los archivos de caché (`data_0`..`data_4`)
> bloqueados incluso con la ventana cerrada si quedan procesos activos —
> verás `Permission denied`/`[Errno 13]`. Desactiva *"Continuar ejecutando
> apps en segundo plano"* en `brave://settings/system` o finaliza los
> procesos `brave.exe` en el Administrador de tareas y reintenta.

### Opciones

```bash
python3 main.py --profile <ruta> --list-id 4qdbQyE --output ./recovery --source all --downloads-dir ~/Downloads --verbose
```

- `--output`: directorio de salida (default `./recovery`)
- `--source`: `all` o lista separada por comas: `history,cache,storage,sessions`
- `--downloads-dir`: carpeta extra opcional (descargas, temporales)
- `--verbose`: logging de depuración en consola

Cada ejecución escribe `recovery/run.log` (siempre en nivel DEBUG, con
timestamps): qué fuente se está escaneando, directorios encontrados, claves
de caché, errores por archivo y tiempos por fuente. Sirve para verificar que
el programa sigue corriendo y para diagnosticar errores.

## Fuentes analizadas

| Fuente | Qué se extrae |
|---|---|
| `History` | URLs, títulos y fechas (copia temporal de SQLite, `mode=ro`) |
| `Cache/Cache_Data` (+ `GPUCache`) | Cabeceras *Simple Cache* (clave = URL), cuerpos gzip/deflate/brotli |
| `Local Storage`, `Session Storage`, `IndexedDB`, `Service Worker/CacheStorage` | Patrones, URLs y payloads comprimidos en archivos leveldb/binarios |
| `Sessions/`, `Current/Last Session+Tabs` | URLs y cadenas de texto del formato binario SNSS |
| `--downloads-dir` | Escaneo genérico de cualquier árbol de archivos |

Patrones buscados: el identificador de la lista, `annas-archive.*`, `/list/`,
`/md5/`, `/isbn/`. El escaneo es binario (no se asume texto plano) y se
identifica el formato (SQLite, SNSS, Simple Cache, gzip, zip) antes de extraer.

## Salida (`./recovery/`)

```
recovery/
├── recovered_books.csv    # título, autor, editorial, isbn, md5, url, fuente, inferred
├── recovered_books.json
├── raw_fragments.txt      # fragmentos HTML/texto con su origen exacto
├── recovered_urls.txt     # todas las URLs recuperadas
└── recovery_report.txt    # resumen: fuentes, archivos, URLs, libros, duplicados, errores
└── run.log                # log de ejecución (DEBUG, con timestamps)
```

Los campos vacíos significan *no recuperado* — nunca se inventa información.
Los registros marcados `inferred` solo contienen un identificador (md5/isbn/url)
sin metadatos asociados.

## Estructura

```
main.py               CLI y orquestación
patterns.py           términos y regex (URL, MD5, ISBN con checksum)
models.py             Finding / BookRecord / SourceStats
scan_utils.py         lectura segura, detección de formato, descompresión
profile_locator.py    autodetección de perfiles Brave
history_scanner.py    History (SQLite)
cache_scanner.py      Simple Cache / blockfile cache
storage_scanner.py    leveldb, IndexedDB, CacheStorage (+ directorios extra)
session_scanner.py    archivos de sesión SNSS
content_extractor.py  metadatos bibliográficos y deduplicación
report_generator.py   CSV/JSON/fragmentos/URLs/reporte
tests/                tests unitarios (unittest)
```

## Probarlo en cualquier computadora

No hace falta tener Brave instalado. Los tests generan un perfil sintético
y verifican la pipeline completa:

```bash
python3 -m unittest discover -s tests
```

Para una demo end-to-end con salida real en `./recovery_demo/`:

```bash
python3 -m tests.fixture
```

```bash
python3 main.py --profile ./demo_profile/Brave-Browser/Default --output ./recovery_demo
```

El perfil sintético incluye History SQLite, una entrada Simple Cache con
cuerpo gzip, archivos leveldb y una sesión SNSS con datos de la lista.

## Límites y privacidad

- No se implementa recuperación de sectores borrados del disco.
- No se extraen cookies, contraseñas ni credenciales; no se realiza ninguna
  petición de red ni se eluden protecciones.
- Todo el procesamiento es local y de solo lectura.
