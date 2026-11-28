# gputune

**Undervolt y overclock guiados y fundamentados para GPUs NVIDIA en Windows**, sobre MSI Afterburner.

*[Read in English](README.md)*

gputune está pensado para usuarios comunes que quieren una tarjeta gráfica más fría, silenciosa o
rápida sin volverse expertos en overclock. Se encarga de las partes donde es fácil equivocarse
(editar la curva, copias de seguridad, aplicar, medir) y respalda cada decisión con una medición en
**tu** tarjeta o una fuente citada. Se puede usar solo o con [Claude Code](https://claude.com/claude-code),
que te guía en todo el proceso con la skill incluida.

> **Estado: alpha (v0.1).** El formato del `.cfg` se verificó con **Afterburner 4.6.6** y una
> **RTX 5070 Ti**. En otras tarjetas empieza con `info`, `show` y `--dry-run`, y aporta tu `.cfg`
> como fixture (ver *Contribuir*).

## ¿Eres nuevo en esto? Empieza aquí

Lee [`docs/fundamentals.md`](docs/fundamentals.md) (10 minutos, en inglés): qué es la curva
voltaje-frecuencia, por qué un undervolt puede hacer la tarjeta *más rápida*, qué es seguro y cómo
distinguir una mejora real del ruido.

## Por qué gputune

- **El ruido engaña.** El mismo perfil dio 7377 y 7263 en 3DMark Steel Nomad. `gputune compare`
  dice si una diferencia es real o ruido.
- **El limitador depende de la carga.** En OCCT la tarjeta chocaba con los 300 W; en Steel Nomad
  usaba 275 W y limitaba la curva. `gputune monitor` lo mide en vez de suponerlo.
- **Escribir el `.cfg` tiene trampas**: Afterburner lo reescribe al cerrarse, los puntos planos usan
  una base ficticia, hace falta ser administrador. gputune lo encapsula con validación y copias de
  seguridad automáticas.

Resultado en la tarjeta de referencia (RTX 5070 Ti, 300 W): Steel Nomad de ~7200 a **7500**, y un
perfil eficiente para el día a día a ~255 W.

## Instalación

Requisitos: Windows, GPU NVIDIA y MSI Afterburner 4.6.6.

### Descarga (recomendado)

1. Descarga `gputune.exe` de la [última versión](https://github.com/farevoir/gputune/releases/latest).
   No hace falta Python.
2. **Haz doble clic.** Se abre el asistente paso a paso (ver abajo), que recuerda dónde te quedaste.

Para los demás comandos, abre una terminal en esa carpeta (clic en la barra de direcciones del
Explorador, escribe `powershell`, Enter) y ejecuta `.\gputune.exe --help`.

El ejecutable no está firmado, así que Windows SmartScreen puede avisar la primera vez
(*Más información → Ejecutar de todas formas*). Cada versión incluye `gputune.exe.sha256` para
verificar la descarga: `Get-FileHash .\gputune.exe`.

### Desde el código (Python 3.10+)

```powershell
git clone https://github.com/farevoir/gputune
cd gputune
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\gputune --help
```

## El asistente: ajustar sin ser experto (y sin IA)

```powershell
gputune guide        # o simplemente doble clic en gputune.exe
```

Tú corres el benchmark y las pruebas de estabilidad; el asistente hace el resto, paso a paso:

1. **Reconoce** tu GPU, Afterburner y perfiles, y elige los puntos de partida de tu modelo.
2. **Línea base**: registra la GPU mientras corres un benchmark y te pide 3 puntuaciones.
3. **Un cambio a la vez**: propone un solo cambio y te dice *por qué*, según lo que midió
   ("tu tarjeta llega a su límite de 293 W, así que más MHz al mismo voltaje puede ayudar").
   Tú confirmas y lo aplica con copia de seguridad.
4. **Mide**: 3 puntuaciones más; el cambio se queda solo si la mejora es **real**, no ruido.
   Un cierre o reinicio del driver vuelve atrás solo.
5. **Se detiene solo** cuando los últimos pasos ya no dan mejoras medibles.
6. **Lista de estabilidad** (VRAM, carga 3D, juego); si algo falla, retrocede a valores más seguros.

Cada regla es determinista y tiene tests (`src/gputune/rules.py`), y cada explicación apunta a
[`docs/fundamentals.md`](docs/fundamentals.md). Puedes cerrarlo cuando quieras: el progreso se guarda.
Los mensajes del asistente están en inglés por ahora.

## Todos los comandos

```powershell
gputune info                                   # resumen de todos los perfiles
gputune show 3                                 # curva del perfil 3 (mV -> MHz, offset)
gputune build --to 4 --offset 437 --cap 3045 --mem 3000 --dry-run   # previsualizar
gputune build --to 4 --offset 437 --cap 3045 --mem 3000             # preparar
gputune apply --profile 4                      # copia de seguridad + UAC + relanzar Afterburner
gputune monitor --seconds 120                  # registrar durante el benchmark
gputune compare --a 7213 7233 7220 --b 7448 7469 7500               # ¿real o ruido?
gputune restore <copia.cfg>                    # volver atrás
```

La herramienta muestra sus mensajes en inglés.

### Con Claude Code

Copia `skills/gpu-tuning` a `%USERPROFILE%\.claude\skills\` y pídele a Claude, por ejemplo,
*"ayúdame a hacer undervolt a mi GPU"*. Claude te responde en tu idioma y sigue el flujo línea base →
un cambio → medir → estabilidad, explicando cada cambio con palabras simples.

## Seguridad

Dentro de los límites de NVIDIA, undervolt y overclock no dañan la tarjeta, pero un ajuste inestable
puede cerrar juegos o reiniciar el driver. gputune hace copia de seguridad antes de cada cambio
(`Documentos\gputune-backups`) y valida cada curva. Úsalo bajo tu responsabilidad.

## Contribuir

Lo más valioso ahora son **fixtures de otras tarjetas**: guarda en Afterburner un perfil de fábrica
(Reset + guardar) y uno con curva plana, y aporta el `.cfg` de `Profiles\VEN_10DE…` en
`tests/fixtures/`. Formato: [`docs/afterburner-cfg.md`](docs/afterburner-cfg.md).
Próximos pasos: [`ROADMAP.md`](ROADMAP.md).

## Licencia

MIT
